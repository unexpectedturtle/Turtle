"""
tools.py - the things Turtle can actually DO.

  * time and date
  * web search (DuckDuckGo: free, no key)
  * open apps and websites (Chrome), Google and YouTube searches
  * music: play songs on Spotify or YouTube, pause, skip, volume (see media.py)
  * reminders (saved in data/reminders.json, so they survive a restart)

The brain decides which tool to use; this file just does the work.

Test every tool once:   python tools.py
"""

import datetime as dt
import json
import logging
import os
import re
import subprocess
import threading
import time

import config
import media
import store
import pc

log = logging.getLogger("turtle.tools")


# ------------------------------------------------------------------ time & date
def now_text() -> str:
    """e.g. 'Tuesday, December 16, 2026, 3:05 PM'"""
    n = dt.datetime.now()
    return f"{n:%A, %B} {n.day}, {n.year}, {n.strftime('%I:%M %p').lstrip('0')}"


# ------------------------------------------------------------------ web search
def web_search(query: str, max_results: int = 5) -> str:
    """Search DuckDuckGo and return the top results as plain text for the brain to read."""
    from ddgs import DDGS

    try:
        results = list(DDGS().text(query, max_results=max_results))
    except Exception as error:  # no internet, rate limited, ...
        return f"(Search failed: {error})"
    if not results:
        return "(No results found.)"
    return "\n".join(f"- {r.get('title', '')}: {r.get('body', '')}" for r in results)


# ------------------------------------------------------------------ apps & websites
def open_app(name: str) -> str:
    """Open an installed app (or a well-known website) by its everyday name. See apps.py for the safety rules."""
    import apps
    key = name.lower().strip().removesuffix(" app")
    if key in media.SITES and not apps.find(key)[0]:
        media.open_site(key)                     # "open youtube" -> the website
        return f"Opening {name}."
    return apps.open_app(name)


def safe_url(url: str):
    """Return a cleaned-up https/http address, or None if it isn't a normal web page.
    Blocks file:, javascript:, data:, app links and anything that looks like a program option."""
    import urllib.parse
    url = str(url).strip()
    if url == "chrome://newtab":
        return url
    if not re.match(r"^https?://", url, re.IGNORECASE):
        if re.match(r"^[a-z][a-z0-9+.-]*:", url, re.IGNORECASE) and not re.match(r"^[\w.-]+:\d+", url):
            return None                          # some other kind of link (file:, javascript:, ...)
        url = "https://" + url
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme.lower() not in ("http", "https") or parts.username or parts.password:
        return None
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", host.lower()) or re.search(r"\s", url):
        return None
    if host.lower() in ("localhost",) or re.fullmatch(r"[\d.]+", host):
        return None                              # no local/IP addresses (your router, other devices...)
    return url


def open_website(url: str) -> str:
    clean = safe_url(url)
    if not clean:
        return "Sorry, that doesn't look like a safe web address, so I didn't open it."
    media.open_in_browser(clean)
    return f"Opened {clean}."


# ------------------------------------------------------------------ reminders
def _is_reminder(item) -> bool:
    return (isinstance(item, dict) and isinstance(item.get("text"), str)
            and isinstance(item.get("due"), (int, float)) and 0 < item["due"] < 4e9)


ROUTINE_LATE = 30 * 60          # seconds

# The Pomodoro method: focus, short break, and a long break after every 4th round. Then it ends.
SHORT_BREAK, LONG_BREAK, ROUNDS = 5, 15, 4


def _next_pomodoro(item):
    """The timer that follows this one, and what to say now. (None, words) when the set is over."""
    state = item["pomodoro"]
    number, work = state["round"], state["work"]
    if time.time() - item["due"] > ROUTINE_LATE:        # the laptop slept: don't fire old breaks
        return None, "Your Pomodoro stopped while the laptop was away."
    if state["phase"] == "focus":
        minutes = LONG_BREAK if number >= ROUNDS else SHORT_BREAK
        following = {"round": number, "work": work, "phase": "break"}
        words = f"Round {number} is done. Take a {minutes} minute {'long ' if number >= ROUNDS else ''}break."
        label = "Pomodoro focus break"
    elif number >= ROUNDS:
        return None, "Your Pomodoro set is finished. Well done!"
    else:
        minutes = work
        following = {"round": number + 1, "work": work, "phase": "focus"}
        words = f"Break is over. Round {number + 1} of {ROUNDS}: {work} minutes of focus."
        label = "Pomodoro focus"
    return {"text": label, "due": time.time() + minutes * 60, "pomodoro": following}, words


def log_focus(minutes: int):
    """Remember finished focus time, for "study this week" on the dashboard."""
    path = config.DATA_DIR / "focus_log.json"
    days = store.read_json(path, dict)
    today = dt.date.today().isoformat()
    days[today] = days.get(today, 0) + int(minutes)
    store.write_json(path, days)


def focus_summary() -> str:
    """Finished Pomodoro and focus time: today and the last 7 days."""
    log = store.read_json(config.DATA_DIR / "focus_log.json", dict)
    today = dt.date.today()
    week = sum(int(log.get((today - dt.timedelta(days=i)).isoformat(), 0) or 0) for i in range(7))
    now = int(log.get(today.isoformat(), 0) or 0)

    def length(minutes):
        hours, rest = divmod(minutes, 60)
        return " and ".join(p for p in (f"{hours} hour{'s' * (hours != 1)}" if hours else "",
                                        f"{rest} minute{'s' * (rest != 1)}" if rest or not hours else "") if p)
    if not week:
        return "No finished focus time yet. Say \"start a pomodoro\" to begin."
    return f"You focused {length(week)} in the last 7 days, {length(now) if now else 'none'} today."


def _routines() -> dict:
    import routines
    return routines.load()


def run_due_routine(item, reminders) -> str:
    """A timed routine's time has come: run it and return what to say."""
    notes = run_actions([{"type": "routine", "name": item["routine"]}], reminders)[0]
    return " ".join(notes)


class Reminders:
    """A small to-remind list saved as JSON. Thread-safe."""

    def __init__(self, path=config.REMINDERS_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.items = [r for r in store.read_json(path, list) if _is_reminder(r)]

    def _save(self):
        store.write_json(self.path, self.items)

    def any_due(self) -> bool:
        now = time.time()
        return any(item["due"] <= now for item in self.items)

    def add(self, text: str, minutes: float = None, at: str = None, repeat: str = None, day: str = None) -> str:
        """Add a reminder `minutes` from now, or at a clock time like '15:30' or '3:30 PM'."""
        when = None
        if at:
            when = _parse_clock_time(at)
            if when is not None and day:
                today = dt.date.today()
                if day in ("tomorrow", "day after tomorrow"):
                    when = dt.datetime.combine(today + dt.timedelta(days=1 if day == "tomorrow" else 2), when.time())
                elif str(day).split()[-1] in WEEKDAYS:
                    ahead = (WEEKDAYS.index(day.split()[-1]) - today.weekday()) % 7
                    if ahead == 0 and (day.startswith("next") or
                                       dt.datetime.combine(today, when.time()) <= dt.datetime.now()):
                        ahead = 7
                    when = dt.datetime.combine(today + dt.timedelta(days=ahead), when.time())
        if when is None and minutes is not None:
            try:
                when = dt.datetime.now() + dt.timedelta(minutes=float(minutes))
            except (ValueError, TypeError, OverflowError):      # "ten", nan, a number too big to be a time
                when = None
        if when is None or not dt.datetime.now() - dt.timedelta(minutes=1) < when < dt.datetime(2090, 1, 1):
            return "Sorry, I didn't catch when to remind you."
        with self.lock:
            item = {"text": text, "due": when.timestamp()}
            if repeat == "daily":
                item["repeat"] = "daily"
            self.items.append(item)
            self.items.sort(key=lambda r: r["due"])
            self._save()
        clock = when.strftime('%I:%M %p').lstrip('0')
        if repeat == "daily":
            return f"Okay, I'll remind you every day at {clock}."
        if day and when.date() > dt.date.today():
            named = "tomorrow" if day == "tomorrow" else f"on {when:%A}"
            return f"Okay, I'll remind you {named} at {clock}."
        return f"Okay, I'll remind you at {clock}."

    def pop_due(self):
        """Remove and return reminders whose time has come."""
        with self.lock:
            now = time.time()          # looked at once: a reminder must never fall between two looks at the clock
            due = [r for r in self.items if r["due"] <= now]
            if due:
                self.items = [r for r in self.items if r["due"] > now]
                for index, item in enumerate(due):
                    if isinstance(item.get("pomodoro"), dict):
                        following, words = _next_pomodoro(item)
                        if following:
                            self.items.append(following)
                        if item["pomodoro"]["phase"] == "focus" and time.time() - item["due"] <= ROUTINE_LATE:
                            log_focus(item["pomodoro"]["work"])
                        due[index] = {**item, "text": words}
                        continue
                    if item.get("focus") and time.time() - item["due"] <= ROUTINE_LATE:
                        log_focus(item["focus"])
                    if item.get("repeat") == "daily":            # ring again tomorrow
                        when = dt.datetime.fromtimestamp(item["due"])
                        while when.timestamp() <= time.time():
                            when += dt.timedelta(days=1)
                        self.items.append({**item, "due": when.timestamp()})
                self.items.sort(key=lambda r: r["due"])
                self._save()
        # A routine that is very late (the laptop slept, or Turtle was off) waits for tomorrow.
        return [r for r in due if not r.get("routine") or time.time() - r["due"] <= ROUTINE_LATE]

    def start_timer(self, text: str, minutes: float, **extra):
        """A focus or Pomodoro timer. A new one replaces the old one."""
        with self.lock:
            self.items = [r for r in self.items if "pomodoro" not in r and "focus" not in r]
            self.items.append({"text": text, "due": time.time() + minutes * 60, **extra})
            self.items.sort(key=lambda r: r["due"])
            self._save()

    def describe(self) -> str:
        """Upcoming reminders as text (the brain sees this so it can answer questions)."""
        with self.lock:
            if not self.items:
                return "none"
            return "; ".join(
                f"{dt.datetime.fromtimestamp(r['due']).strftime('%a %I:%M %p')}: {r['text']}"
                + (" (every day)" if r.get("repeat") == "daily" else "")
                for r in self.items)

    def add_routine(self, name: str, at: str) -> str:
        """Run a routine ("study mode") every day at this time. One time per routine."""
        when = _parse_clock_time(at)
        if when is None or name not in _routines():
            return "Sorry, I didn't catch which routine and when."
        with self.lock:
            self.items = [r for r in self.items if r.get("routine") != name]
            self.items.append({"text": f"{name} mode", "due": when.timestamp(), "repeat": "daily", "routine": name})
            self.items.sort(key=lambda r: r["due"])
            self._save()
        return f"Okay, I'll start {name} mode every day at {when.strftime('%I:%M %p').lstrip('0')}."

    def stop_routine(self, name: str) -> str:
        with self.lock:
            kept = [r for r in self.items if r.get("routine") != name]
            if len(kept) == len(self.items):
                return f"{name.title()} mode isn't timed."
            self.items = kept
            self._save()
        return f"Okay, {name} mode won't start by itself any more."

    def cancel(self, kind: str = "reminder", what: str = "") -> str:
        """Cancel one reminder (by its words or time), or all of them."""
        words = what.lower().split()
        everything = "all" in words or "every" in words or (kind == "reminders" and not words)
        words = [w for w in words if w not in ("all", "every", "of", "my", "the", "a", "an", "to", "for", "at", "that")]
        clock = _parse_clock_time(" ".join(words)) if words else None
        with self.lock:
            matches = [r for r in self.items if not r.get("routine")]   # timed routines have their own "stop"
            if kind.startswith("alarm"):
                matches = [r for r in matches if "alarm" in r["text"].lower() or "wake" in r["text"].lower()]
            elif kind.startswith("timer"):
                matches = [r for r in matches if re.search(r"timer|focus|pomodoro", r["text"].lower())]
            if clock:
                matches = [r for r in matches
                           if dt.datetime.fromtimestamp(r["due"]).strftime("%H:%M") == clock.strftime("%H:%M")]
            elif words:
                matches = [r for r in matches if all(w in r["text"].lower() for w in words)]
            if not matches:
                return "I couldn't find that one."
            if len(matches) > 1 and not (everything or kind.endswith("s")):
                names = ", ".join(r["text"] for r in matches[:4])
                return f"There are {len(matches)}: {names}. Tell me which one, or say cancel all reminders."
            self.items = [r for r in self.items if r not in matches]
            self._save()
        return "Cancelled." if len(matches) == 1 else f"Cancelled {len(matches)}."

    def mark_snoozed(self):
        """The newest "snooze" alarm, so "turn off the alarm" knows it belongs to the one that rang."""
        with self.lock:
            fresh = [r for r in self.items if r["text"] == "Wake up! It's your alarm" and not r.get("repeat")]
            if fresh:
                min(fresh, key=lambda r: r["due"])["snoozed"] = True
                self._save()

    def quiet(self) -> str:
        """"Turn off the alarm" just after it rang: its snooze goes too, other alarms stay (and are named)."""
        with self.lock:
            self.items = [r for r in self.items if not r.get("snoozed")]
            self._save()
            later = [r["due"] for r in self.items if "alarm" in r["text"].lower()]
        if not later:
            return "Okay, the alarm is off."
        clock = dt.datetime.fromtimestamp(min(later)).strftime("%I:%M %p").lstrip("0")
        return f"Okay, the alarm is off. Your next alarm is still set for {clock}."

    def time_left(self) -> str:
        """How long until the next timer (or, without one, the next reminder)."""
        with self.lock:
            timers = [r for r in self.items if re.search(r"timer|focus|pomodoro", r["text"].lower())]
            item = (timers or self.items or [None])[0]
        if not item:
            return "Nothing is running."
        minutes = max(0.0, (item["due"] - time.time()) / 60)
        if minutes > 60:
            hours, rest = divmod(round(minutes), 60)
            left = _say_duration(hours * 60) + (f" and {_say_duration(rest)}" if rest else "")
        else:
            left = _say_duration(minutes)
        if "pomodoro" in item:
            state = item["pomodoro"]
            what = "focus" if state["phase"] == "focus" else "break"
            return f"{left} left of {what}, round {state['round']} of {ROUNDS}."
        name = "your focus time" if "focus" in item["text"].lower() else "your timer" if timers else item["text"]
        return f"{left} left until {name}." if not timers else f"{left} left on {name}."

    def clear(self) -> str:
        with self.lock:
            self.items = [r for r in self.items if r.get("routine")]
            self._save()
        return "All reminders cleared."


def _parse_clock_time(text: str):
    """'15:30', '3:30 pm', '3 pm' -> the next datetime at that time."""
    m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)?\s*$", text.lower())
    if not m:
        return None
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ampm:
        hour = hour % 12 + (12 if ampm.startswith("p") else 0)
    if hour > 23 or minute > 59:
        return None
    when = dt.datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
    if when <= dt.datetime.now():
        when += dt.timedelta(days=1)
    return when


# ------------------------------------------------------------------ instant answers
def _installed(name: str) -> bool:
    import apps
    return apps.find(name)[0] is not None


NOT_NAMES = set("""a an the later tomorrow tonight today now soon back again please at in on when if
    after before and or up around this next every something about by from for to so then once morning
    evening night anytime whenever sometime first instead not""".split())


def memory_reply(t: str):
    """'My name is Sam', 'remember that...', 'what's my name?', 'forget everything about me'."""
    import memory
    called = re.search(r"\bcall me ([a-z][a-z'-]{1,20})\b", t)
    if called and (called.group(1) in NOT_NAMES or re.search(r"\b(remind|wake)\b", t)):
        called = None                        # "can you call me later" is not a name
    m = (called
         or re.search(r"^(?:my name is|my name's|i am called|i'm called) ([a-z][a-z'-]{1,20})(?: [a-z'-]{1,20})?$", t))
    if m and not re.search(r"\b(don't|do not|never|stop) call me\b", t):
        name = memory.set_name(m.group(1))
        hook = UI_HOOKS.get("name")
        if hook:
            hook(name)
        return f"Nice to meet you, {name}. I'll remember that.", []
    if re.fullmatch(r"what('s| is) my name|do you (know|remember) my name|who am i", t):
        name = memory.name()
        return (f"Your name is {name}." if name else "I don't know your name yet. Tell me: my name is..."), []
    m = re.fullmatch(r"(?:please )?(?:remember (?:that )?|(?:don't|do not|never) forget that )(.{3,200})", t)
    if m and not re.match(r"(?:to|me to|when|how|if|whether|the time|that time) ", m.group(1)):        # "remind me to..." style goes to reminders
        swap = {"i": "you", "i'm": "you're", "am": "are", "my": "your", "me": "you", "mine": "yours", "myself": "yourself"}
        fact = " ".join(swap.get(word, word) for word in m.group(1).split())
        memory.add_fact(fact[:1].upper() + fact[1:])                  # "I study IT" -> "You study IT"
        return "Okay, I'll remember that.", []
    if re.fullmatch(r"what do you (know|remember) about me|what do you remember", t):
        data = memory.load()
        import diary
        talks = diary.count()
        if not data["name"] and not data["facts"]:
            return ("No facts yet" + f", but I remember {talks} of our talks. Ask me about one." if talks
                    else "I don't know anything about you yet."), []
        parts = ([f"Your name is {data['name']}."] if data["name"] else []) + data["facts"][-5:]
        more = len(data["facts"]) - 5
        if more > 0:
            parts.append(f"And {more} more thing{'s' if more > 1 else ''}. Ask me about any of them.")
        return " ".join(p if p.endswith(".") else p + "." for p in parts), []
    if re.fullmatch(r"(please )?(forget (that|this)|forget what i( just)? said|forget the last thing( i said)?|don't remember (that|this))", t):
        return ("Okay, I've forgotten that." if memory.forget_last() else "There's nothing to forget."), [{"type": "forgot"}]
    if re.fullmatch(r"forget (everything|all)( about me)?|forget my name|delete (my|your) memory", t):
        if not memory.forget_all():
            return "I forgot the facts, but I couldn't delete our old talks. Please try again in a moment.", [{"type": "forgot"}]
        hook = UI_HOOKS.get("name")
        if hook:
            hook("")
        return "Okay, I've forgotten everything about you.", [{"type": "forgot"}]
    return None


def fix_misheard(text: str) -> str:
    """Speech recognition often writes "Notion" as "motion". Put it back, but only where an app or
    widget is meant, so "the laws of motion" stays as it is."""
    text = re.sub(r"\b(voice (?:message|note) to (?:my|the) )(?:television|delegate|telegraph|telegramme)\b", r"\1telegram", text, flags=re.IGNORECASE)
    # typed on a phone (or misheard): the words for the two settings people ask for most
    text = re.sub(r"\b(?:valume|volum|volyume|vollume|volumn|volumme)\b", "volume", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:brightnes|britness|brightnas|brigtness|brightnees|birghtness|brighness|brightnessss?)\b", "brightness", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(open|launch|start|close|show( me)?|go to)( the| my| a)? motion\b", r"\1\3 notion", text,
                  flags=re.IGNORECASE)
    text = re.sub(r"\bmotion(?= (app|widget|page|shortcuts?)\b)", "notion", text, flags=re.IGNORECASE)
    # "notes" comes out as "nodes": only at the end of a notes command, so networking "nodes" stay.
    return re.sub(r"^((?:read|show( me)?|delete|remove|clear|add to)( all)?(?: my| the| that| this)( last)?) node(s?)(?=[\s.!?]*$)",
                  r"\1 note\5", text, flags=re.IGNORECASE)


CALLED = f"(?:turtle|{config.NAME.lower()})"       # it always answers to Turtle too


# "Don't play music", "he told me to turn off the lights": not an order to do it. The brain decides.
NOT_AN_ORDER = re.compile(
    r"(?:(?:please|no|and|but|so|okay|ok|well|just|now|hey) )*(?:"
    r"(?:don't|dont|do not|never|you (?:shouldn't|should not|must not|can't)|i (?:don't|dont|do not|didn't|never) (?:want|need|ask|said?|tell|told))\b"
    r"(?! ?(?:mind|forget|let me forget)\b)"
    r"|(?:he|she|they|someone|somebody|everyone|mom|dad|my \w+) (?:just )?(?:said|says|told|tells|asked|asks|wants?|wanted)\b)")


def quick_reply(text: str, remote=False, _split=True):
    """
    Answer the simplest requests instantly, without asking the AI (saves a few seconds).
    Returns (spoken_reply, actions) or None if the brain should handle it.
    """
    text = text.replace("\u2019", "'")                    # phones write don\u2019t with a curly apostrophe
    parts = [p.strip() for p in re.split(r"(?<=[a-z0-9])[.!?]+\s+(?=[A-Z])", text.strip())] if _split else []
    plain = [re.sub(rf"^(?:hey )?{CALLED}[\s,]+", "", re.sub(r"[^\w\s]", "", s.lower())).strip() for s in parts]
    if len(parts) >= 2 and len(set(plain)) == 1:            # "Open Spotify. Hey Turtle, open Spotify.": said twice, done once
        return quick_reply(parts[-1], remote, _split=False)
    if 2 <= len(parts) <= 3:                      # "Cancel the focus mode. Put the timer for five minutes."
        found = [quick_reply(p, remote, _split=False) for p in parts]
        if all(found) and not any(len(f[1]) > 1 for f in found) and all(f[1] for f in found):
            actions = [a for f in found for a in f[1]]
            alone = {"webcheck", "pccheck", "dictate", "telegram", "lab", "routine_timer", "routine", "copied", "screen", "quiz", "translate",
                     "file", "tutor", "news", "disk", "clear_reminders", "sleep", "click"}      # these need your full attention, one at a time
            if any(a["type"] in alone for a in actions):
                return None                       # the brain decides: nothing is silently dropped
            # "Open the music. Play the music." is one wish said twice, and music takes seconds to start
            if not any(actions.count(a) > 1 for a in actions) and sum(a["type"] == "play_music" for a in actions) <= 1:
                return " ".join(f[0] for f in found if f[0]), actions
    t = re.sub(r"[,!?]|\.(?!\w)", "", plain_meridiem(text.lower())).strip()   # keep dots inside "github.com"
    t = re.sub(rf"^(hey )?{CALLED} ", "", t)
    t = fix_misheard(t)
    t = re.sub(r"^lay (the |some |my )?music$", r"play \1music", t)                  # "play" heard as "lay"
    t = re.sub(r"(?<=\w) for me$", "", t)                                       # "open notion for me"
    t = re.sub(r"^(?:i(?:'d| would)? (?:want|like|need) (?:you )?to|i wanna|let's) (?=(?:open|close|launch|start|play|set|turn|show|check|lock|mute|pause|cancel|take|add|search|go)\b)", "", t)
    extra = parse_extras(text)
    if extra:
        return "", [extra]
    import clicker
    import clip
    import files
    import habits
    import missed
    import proactive
    import pcsec
    import phone_files
    import screen
    import selfcheck
    import study
    import webcheck
    if re.fullmatch(r"(?:please )?(?:set ?up|start|turn on|connect|open)(?: the| my)? telegram(?: bot)?", t):
        return "", [{"type": "telegram", "do": "setup" if re.search(r"\bset ?up\b", t) else "start"}]
    what = r"(?:(?:all )?(?:my )?(?:reminders|timers|alarms)(?: and (?:reminders|timers|alarms))?)"
    if re.fullmatch(rf"(?:please )?(?:also |always )?(?:send|forward|copy|message|tell) {what} to (?:my )?(?:telegram|phone)(?: too| as well)?", t):
        return "", [{"type": "telegram", "do": "copy_on"}]
    if re.fullmatch(rf"(?:please )?(?:stop|don't|do not) (?:sending|forwarding|copying|send|forward|copy) {what} to (?:my )?(?:telegram|phone)(?: any ?more)?", t):
        return "", [{"type": "telegram", "do": "copy_off"}]
    if re.fullmatch(r"(?:please )?(?:stop|turn off|switch off|disconnect)(?: the| my)? telegram(?: bot)?", t):
        return "", [{"type": "telegram", "do": "stop"}]
    name = r"(?:my )?(?!(?:me|my|us|you|him|her|them|the|a|an|this|that|it|everyone|all|phone|telegram|mobile|cell)\b)(?P<name>[a-z\u00c0-\u024f]{2,20})"
    contact = (re.fullmatch(rf"(?:please )?(?:add|link|connect) (?:a |another )?(?:telegram )?contact(?: called| named)? {name}", t)
               or re.fullmatch(rf"(?:please )?(?:add|link|connect) {name} (?:as a (?:telegram )?contact|to telegram|on telegram)(?: as a contact)?", t))
    if contact:
        return "", [{"type": "telegram", "do": "contact_add", "name": contact["name"]}]
    forget = (re.fullmatch(rf"(?:please )?(?:forget|remove|delete) (?:the )?(?:telegram )?contact {name}", t)
              or re.fullmatch(rf"(?:please )?(?:forget|remove|delete) {name} (?:from|as) (?:my )?(?:telegram )?contacts?", t))
    if forget:
        return "", [{"type": "telegram", "do": "contact_remove", "name": forget["name"]}]
    if re.fullmatch(r"(?:please )?(?:who (?:are|is) (?:in )?my|list my|show my|what are my) telegram contacts", t):
        return "", [{"type": "telegram", "do": "contact_list"}]
    # a message to a contact keeps your own capital letters and punctuation
    own = re.sub(rf"^(?:hey )?{CALLED}[\s,]+", "", text.strip(), flags=re.I)
    sep = r"(?:(?:saying|that says|and say|to say|that|:)\s*)"
    send = (re.fullmatch(rf"(?:please )?send {name} an? (?P<voice>voice )?(?:message|note),? ?{sep}(?P<say>.{{1,500}})", own, re.I | re.S)
            or re.fullmatch(rf"(?:please )?send an? (?P<voice>voice )?(?:message|note) to {name},? ?{sep}(?P<say>.{{1,500}})", own, re.I | re.S)
            or re.fullmatch(rf"(?:please )?(?:text|message) {name},? ?{sep}?(?P<voice>)(?P<say>.{{1,500}})", own, re.I | re.S))
    if send:
        return "", [{"type": "telegram", "do": "contact_send", "name": send["name"].lower(), "say": send["say"].strip(),
                     "voice": bool(send["voice"])}]
    me = r"(?:my |the )?(?:phone|telegram|mobile|cell)"
    ask = r"(?:(?:can|could|would) you )?(?:please )?"
    note = re.fullmatch(rf"{ask}(?:send|text|write) (?:(?:me|{me}) )?(?:a |the )?(?:normal |text |written )?(?:message|text)(?: (?:to|on) (?:{me}|me))?"
                        r",?\s*(?:and (?:say|tell me|write)|saying|that says|that|to say|:)\s*(.{1,500})", own, re.I | re.S)
    if note:
        return "", [{"type": "telegram", "do": "message", "say": note.group(1).strip()}]
    call = re.fullmatch(rf"{ask}(?:(?:call|ring|phone) (?:{me}|me)|(?:send|give|record|make) (?:me |{me} )?(?:a |the )?(?:voice ?)(?:(?:message|note|mail|recording)(?: (?:to|on|for) (?:{me}|me))?|(?:to|on) (?:{me}|me))"
                        rf"|(?:a |the )?voice ?(?:message|note)(?: (?:to|on|for) (?:{me}|me))?)"
                        r"(?: bot| on telegram| with telegram| on (?:my |the )?(?:phone|telegram))?(?: please| now)?(?: (?:and (?:say|tell me|tell)|saying|that says|to say) (.{1,300}))?", t)
    if call:
        return "", [{"type": "telegram", "do": "call", "say": call.group(1) or ""}]
    wanted = phone_files.parse(own)
    if wanted:
        return "", [{"type": "telegram", "do": wanted[0], "query": wanted[1]}]
    if re.fullmatch(rf"{ask}send (?:me )?(?:a |the )?voice (?:message|note)(?: (?:to|on) (?:{me}|me))? and (?:say|tell me)", t.rstrip(". ")):
        return "What should it say? Say it all at once, like: send me a voice message and say dinner is ready.", []
    job = webcheck.parse(t) or pcsec.parse(t)
    if job:
        return "", [job]
    # "explain this error", "quiz me on...", "read this", "find my CV"
    import tutor
    job = missed.parse(t) or selfcheck.parse(t) or habits.parse(t) or proactive.parse(t) or screen.parse(t) or study.parse(t) or clip.parse(t) or files.parse(t) or tutor.parse(t) or clicker.parse(t)
    if job:
        return "", [job]
    daily = parse_daily(t)
    if daily:
        return "", [daily]
    remembered = None if remote else memory_reply(t)       # it changes things while reading them
    if remembered is not None:
        return remembered
    if re.fullmatch(r"(who|what) are you|introduce yourself|what('s| is) your name", t):
        return f"I'm {config.NAME}, your assistant on this laptop. Ask me what I can do.", []
    if re.fullmatch(r"how are you( doing)?( today)?|how('s| is) it going|you (okay|ok|good)", t):
        import random
        return random.choice(["Slow and steady, thanks. What do you need?", "All good in my shell. What can I do?",
                              "I'm great, thanks for asking. What's next?"]), []
    if re.match(r"(bye|goodbye|good night|see you( later| soon| tomorrow)?)\b", t) and len(t.split()) <= 9 \
            and not re.search(r"\b(means?|song|play|movie|remind|is|was)\b", t):
        return ("Good night." if t.startswith("good night") else "See you."), [{"type": "sleep"}]
    if re.fullmatch(r"(what (can you|you can) do|what can i (say|ask)( you)?|help( me)?)", t):
        return ("I can open and close apps, play music, set reminders, give you a morning briefing, change volume, "
                "brightness and laptop modes, take screenshots, take notes, do sums, type what you dictate, "
                "keep your to-do list and calendar, find your files, read text you copied, explain what's on your screen, "
                "translate, quiz you, run a focus or Pomodoro timer, check the security of your laptop or website, "
                "lock the laptop, practise hacking safely in a practice lab, and search the web."), []
    if re.fullmatch(r"(?:(?:can|could) you )?(?:please )?(?:(?:tell me|do you know) )?(?:(what('s| is) )?(the )?time( is it)?|what time (is it|it is))"
                    r"( now)?(?: please)?", t):
        return f"It's {dt.datetime.now().strftime('%I:%M %p').lstrip('0')}.", []
    if re.fullmatch(r"(?:what|which) (?:version|release) (?:are you|is (?:this|turtle)|of turtle (?:is this|am i using))"
                    r"(?: (?:am i|i am) (?:using|running))?|(?:turtle )?version|what'?s your version", t):
        return f"I'm Turtle, version {config.VERSION}.", []
    if re.fullmatch(r"(what('s| is) )?(today'?s |the )?date( today)?|(?:what|which) day is (it|today)( today)?", t):
        return f"Today is {now_text().rsplit(',', 1)[0]}.", []
    if NOT_AN_ORDER.match(t):
        return None
    m = re.fullmatch(r"(?:(?:can|could|would) you )?(?:please )?(?:open|launch|start) (?:the |my )?(.+?)(?: app)?(?: please)?", t)
    if m and m.group(1) not in media.SITES and _installed(m.group(1)):
        return f"Opening {m.group(1)}.", [{"type": "open_app", "name": m.group(1)}]
    if re.fullmatch(r"(that's all|never ?mind|go to sleep|stop|goodbye|bye|(no )?thanks?|(no )?thank you)( " + CALLED + ")?", t):
        return "Okay.", [{"type": "sleep"}]
    # Laptop and music commands come first, so "turn off the keyboard light" isn't "turn off" = sleep.
    early = parse_laptop(t) or parse_music_or_web(t)
    if early and early["type"] in ("laptop", "media"):
        return "", [early]
    off = parse_alarm_off(t)                    # before "turn off" = go to sleep
    if off:
        return "", [off]
    # "Turn off", "shut up", "be quiet", "stop listening"... anywhere in a short sentence = go to sleep.
    about_it = re.match(r"(what|how|why|when|where|who|does|do|is|are)\b", t) or \
        re.search(r"\bmean(s|ing)?\b|\b(don't|do not) (want (to|you to) )?(go|turn|stop|be|shut)\b", t)
    if len(t.split()) <= 8 and not about_it and re.search(
            r"\b(turn (it )?off(?! (your|my|his|her|their|a) )|shut up|be quiet|go away|stop (it|talking|listening)|leave me alone|"
            r"go to sleep|not talking to you|i'?m not talking to you)\b", t):
        return "Okay.", [{"type": "sleep"}]
    job = parse_pc(t)
    if job:
        return "", [job]
    managing = parse_reminder_control(t)
    if managing:
        return "", [managing]
    reminder = parse_reminder(t)
    if reminder:
        return "", [reminder]
    action = parse_laptop(t) or parse_music_or_web(t)
    if action:
        say = ""
        if action["type"] == "open_website":
            name = next((k for k, v in media.SITES.items() if v == action["url"]), action["url"])
            say = "Opening a new tab." if "newtab" in action["url"] else f"Opening {name}."
        return say, [action]
    return None


WORD_NUMBERS = {"zero": 0, "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
                "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "a hundred": 100, "max": 100,
                "maximum": 100, "full": 100, "half": 50, "minimum": 5}


def parse_laptop(t: str):
    """
    Laptop controls, understood exactly:
      "volume 40", "set the volume to 70 percent", "mute", "brightness 50", "make the screen brighter",
      "turbo mode", "switch to silent mode", "turn off the keyboard light", "keyboard light high"
    """
    t = re.sub(r"\b(please|for me|on my laptop|of my laptop|my laptop's|the laptop's)\b", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    number = re.search(r"\b(\d{1,3})\s*(?:%|percent)?|\b(a hundred|zero|ten|twenty|thirty|forty|fifty|sixty|"
                       r"seventy|eighty|ninety|hundred|max(?:imum)?|full|half|minimum)\b", t)
    value = None
    if number:
        value = int(number.group(1)) if number.group(1) else WORD_NUMBERS[number.group(2)]
    # --- Turtle's own settings page
    if re.search(rf"\b({CALLED}'?s? settings|settings (of|for) {CALLED}|(your|the) ({CALLED} )?settings|settings page|"
                 rf"change (your|{CALLED}'?s?) settings)\b", t) and not re.search(r"\b(windows|system|display|sound)\b", t):
        return {"type": "laptop", "do": "settings", "value": 0}
    # --- desktop widgets: "make me a Claude widget", "close all widgets"
    m = re.search(r"\b(claude|cloud|clod|notion|clock|time|system|stats|usage|music|spotify|to[- ]?do(?: list)?|tasks?|all|the)?\s*widgets?\b", t)
    if m:
        kind = {"cloud": "claude", "clod": "claude", "time": "clock", "stats": "system", "usage": "system",
                "spotify": "music", "the": None}.get(m.group(1), m.group(1))
        if kind and re.match(r"to[- ]?do|task", kind):
            kind = "todo"
        if re.search(r"\b(close|remove|delete|hide|get rid of)\b", t):
            return {"type": "widget", "kind": kind or "all", "show": False}
        if kind and kind != "all":
            return {"type": "widget", "kind": kind, "show": True}
    # --- the dashboard (laptop usage screen)
    if re.search(r"\b(close|hide)\b.*\b(dashboard|monitor|stats|usage)\b", t):
        return {"type": "dashboard", "show": False}
    numbers = r"(usage|stats|statistics|percentages?)"
    if re.fullmatch(r"(?:laptop|computer|pc|system) (?:status|health)|how(?:'s| is) my (?:laptop|computer|pc)(?: running| going)?", t):
        return {"type": "dashboard", "show": True}
    if re.search(rf"\b(dashboard|system (monitor|status|stats)|how('s| is) my (laptop|computer|pc) doing|"
                 rf"(cpu|gpu|ram|memory|processor) (usage|load|percentages?)|how much (ram|memory|cpu)|"
                 rf"(laptop|computer|pc|system) {numbers}|{numbers} (of|on|for) (my |the )?(laptop|computer|pc))\b", t) \
            or re.fullmatch(rf"((show|open)( me)? )?(the |my )?{numbers}|what('s| is| does) the usage|"
                            rf"(show|open|check)( me)?( the| my)? (cpu|gpu|ram|processor|graphics card|memory)", t):
        return {"type": "dashboard", "show": True}
    # --- performance modes (ASUS Armoury Crate modes)
    # Only "... mode" / "... profile", or a clear order ending in the mode's name. Never a question.
    modes = r"(turbo|game|gaming|silent|quiet|performance|balanced)"
    ask = r"(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you |i want |give me )?"
    m = (re.fullmatch(rf"{ask}(?:(?:switch|set|put|turn on|activate|enable|go|change|use)\b.*?)??(?: ?the )? ?"
                      rf"{modes} (?:mode|profile)(?: on)?", t)
         or re.fullmatch(rf"{ask}(?:set|switch|change|put)(?: the| my)?(?: laptop| pc)? (?:mode|profile)(?: to| into)? {modes}", t)
         or re.search(rf"\b(?:switch|set|put|go)(?: (?:my |the )?(?:laptop|computer|pc|it))?(?: (?:to|into|in|on))?"
                      rf"(?: the)? {modes}$", t))
    if m and "keyboard" not in t and not re.match(r"(is|are|am|was|what|what's|why|how|does|do|did)\b", t):
        return {"type": "laptop", "do": "mode", "value": m.group(1)}
    # --- keyboard lights (ASUS Aura): colour, effects, brightness
    t = re.sub(r"^keys (?=\w)", "keyboard light ", t)                      # "keys off" (the phone's /keys command)
    if re.search(r"\bkeyboard\b|\bbacklight\b|\brgb\b", t) and not re.match(r"(how|why|when|who|is|are|does|do|did)\b", t) and re.search(
            r"\b(light|lights|lighting|backlight|led|leds|rgb|brightness|bright|brighter|dim|dimmer|colou?rs?|"
            r"rainbow|breathing|breathe|strobe|flash|cycle|effect|off|red|blue|green|purple|pink|white|yellow|"
            r"orange|cyan|teal|magenta|violet|lime|gold|turquoise)\b", t):
        import aura
        names = sorted(aura.COLOURS, key=len, reverse=True)                       # "light blue" before "blue"
        colour = next((n for n in names if re.search(rf"\b{n}\b", t)), None)
        effect = ("rainbow" if "rainbow" in t else "breathing" if re.search(r"\bbreath(e|ing)\b", t)
                  else "colour cycle" if re.search(r"\b(colou?r )?cycle\b", t)
                  else "strobe" if re.search(r"\b(strobe|flash(ing)?)\b", t) else None)
        if effect:
            return {"type": "laptop", "do": "keyboard_effect", "value": effect}
        if colour:
            return {"type": "laptop", "do": "keyboard_colour", "value": colour}
        if re.search(r"\bcolou?rs?\b", t):
            return {"type": "laptop", "do": "keyboard_colour", "value": "ask"}
        if re.search(r"\b(off|disable)\b", t):
            return {"type": "laptop", "do": "keyboard", "value": 0}
        if value is not None and re.search(r"\bbrightness|bright|percent|%|light|lights|backlight\b", t):
            return {"type": "laptop", "do": "keyboard", "value": max(0, min(3, round(min(value, 100) / 100 * 3)))}
        level = (1 if re.search(r"\b(low|dim|dimmer|lowest|darker)\b", t) else
                 2 if re.search(r"\b(medium|middle|mid|half)\b", t) else 3)
        return {"type": "laptop", "do": "keyboard", "value": level}
    # --- screen brightness
    order = r"^(?:(?:can|could) you |i want |now |and |okay |ok )?(set|put|turn|change|make|raise|lower|increase|decrease|reduce|dim|brighten)\b"
    if (re.search(r"\b(brightness|brighter|dimmer|dim|darker)\b", t) or ("screen" in t and re.search(order, t))) \
            and "keyboard" not in t and len(t.split()) <= 10 and not re.match(r"(what|how|why|is|are|does|do)\b", t):
        if value is not None and "brightness" in t or (value is not None and "screen" in t):
            return {"type": "laptop", "do": "brightness", "value": value}
        if re.search(r"\b(up|brighter|more|increase|raise)\b", t):
            return {"type": "laptop", "do": "brightness_change", "value": 20}
        if re.search(r"\b(down|dimmer|dim|darker|less|decrease|lower)\b", t):
            return {"type": "laptop", "do": "brightness_change", "value": -20}
    # --- volume (sound)
    if value is not None and re.fullmatch(
            r"(?:(?:can|could) you |i want |now |and |okay |ok )?"
            r"(?:(?:set|put|turn|change|make|raise|lower|increase|decrease|reduce) )?(?:up |down )?"
            r"(?:the |my |laptop |system )*(?:volume|sound)(?: level)?(?: up| down)?(?: (?:to|at|by))?"
            r"(?: a)? [a-z0-9]+ ?(?:%|percent)?", t):
        return {"type": "laptop", "do": "volume", "value": value}
    if re.fullmatch(r"(mute|unmute)( the)?( sound| volume| laptop)?", t):
        return {"type": "laptop", "do": "mute"}
    return None


WEB_VERBS = r"(?:can you |could you |please |just )*(?:open|go to|launch|start|turn on|show me|bring up|take me to)"


def parse_music_or_web(t: str):
    """
    Music and browser requests, understood exactly (no AI needed):
      "play music", "play believer on spotify", "play lofi on youtube", "next song", "pause",
      "louder", "open youtube", "open a new tab", "search google for pizza", "youtube cat videos"
    Returns an action dict, or None.
    """
    t = re.sub(r"\b(please|for me|right now)\b", "", t)
    t = re.sub(r"^(so|okay|ok|and|now|um|uh|hey|yeah|well|then)\b ?", "", t.strip())
    t = re.sub(r" (com|org|net|io|ai|co|dev|uk|edu|gov)\b", r".\1", t)    # "github com" -> "github.com"
    t = re.sub(r"\s+", " ", t).strip()
    # --- music controls
    if re.fullmatch(r"(?:(?:can|could) you )?(?:please )?(?:(pause|stop|turn off|mute)( the| my)? (music|song|spotify|video)|pause( it)?)", t):
        return {"type": "media", "key": "play_pause_off"}
    if re.fullmatch(r"(resume|continue|unpause)( the| my)?( music| song| spotify)?", t):
        return {"type": "play_music", "query": ""}
    if re.fullmatch(r"(next|skip)( this)?( song| track| one| music)?|(play|put on|turn on)( the)? next (song|track|one|music)", t):
        return {"type": "media", "key": "next"}
    if re.fullmatch(r"(previous|last|go back( to the)?( previous)?)( song| track)", t):
        return {"type": "media", "key": "previous"}
    if re.fullmatch(r"(turn (it |the volume |the music )?up|turn up( the)? (volume|music|sound)|increase( the)? volume|"
                    r"(volume|sound) up|louder|make it louder)", t):
        return {"type": "media", "key": "volume_up"}
    if re.fullmatch(r"(turn (it |the volume |the music )?down|turn down( the)? (volume|music|sound)|(decrease|lower)( the)? volume|"
                    r"(volume|sound) down|quieter|make it quieter)", t):
        return {"type": "media", "key": "volume_down"}
    # --- play something
    if re.fullmatch(r"(play|put on|turn on|start)( it)? again|play it", t):
        return {"type": "play_music", "query": ""}
    if re.search(r"\b(?:play|put on|turn on|open|start)(?: the| some| my)? music\b|\bput (?:the |some |my )?music on\b", t) \
            and not re.search(r"\bmusic (?:by|from|of)\b", t):
        app = "youtube" if "youtube" in t else "spotify"
        return {"type": "play_music", "query": "popular music mix" if app == "youtube" else "", "app": app}
    m = re.fullmatch(r"(?:can you |could you |please |just )*(?:play|put on|turn on|start)"
                     r"(?: me)?(?: some| the| my| a)? ?(music|songs?|spotify|something|playlist)?"
                     r"(?: (?:in|on|from|with) (?:the )?(spotify|youtube)(?: app)?)?", t)
    if m and (m.group(1) or m.group(2)):
        if m.group(2) == "youtube":
            return {"type": "play_music", "query": "popular music mix", "app": "youtube"}
        return {"type": "play_music", "query": ""}
    m = re.fullmatch(r"(?:can you |could you |please |just )*(?:play|put on)(?: me)? (?:the song |the video )?(.+?)"
                     r"(?: (?:in|on|from|with) (?:the )?(spotify|youtube)(?: app)?)?", t)
    if m and m.group(1) not in ("it", "that", "this", "again", "something") \
            and not re.search(r"\bwith me\b|^(?:a )?(?:game|games|chess)\b|^(?:is|are|was|were|by ear)\b", m.group(1)):
        app = m.group(2) or ("youtube" if re.search(r"\bvideos?\b", m.group(1)) else "spotify")
        return {"type": "play_music", "query": m.group(1), "app": app}
    m = re.fullmatch(r"(?:i want to|i wanna|let me) (?:watch|see) (.+?)(?: on youtube)?", t)
    if m:
        return {"type": "play_music", "query": m.group(1), "app": "youtube"}
    # --- searches in the browser
    m = re.fullmatch(r"(?:search|look up|find)(?: on)? youtube(?: for)? (.+)|(?:search|look up|find) (.+?) on youtube|youtube (.+)", t)
    if m:
        return {"type": "youtube_search", "query": re.sub(r"^for ", "", next(g for g in m.groups() if g))}
    m = re.fullmatch(r"(?:search|look up)(?: on)? google(?: for)? (.+)|(?:search|look up|find) (.+?) on google|google (.+)", t)
    if m:
        return {"type": "google_search", "query": re.sub(r"^for ", "", next(g for g in m.groups() if g))}
    # --- websites: "open youtube", "go to github", "open a new tab", "turn on the youtube"
    m = re.fullmatch(rf"{WEB_VERBS} (?:the |my )?(.+?)(?: website| site| page)?(?: in (?:chrome|the browser))?", t)
    if m:
        name = m.group(1)
        if name in media.SITES or re.fullmatch(r"[\w-]+(\.[\w-]+)+", name):
            return {"type": "open_website", "url": media.SITES.get(name, name)}
        if name in ("chrome", "google chrome", "the browser", "browser", "a tab", "tab", "new tab"):
            return {"type": "open_website", "url": "chrome://newtab"}
    if re.fullmatch(r"(?:search|open) (?:on )?(youtube|google)", t):
        return {"type": "open_website", "url": media.SITES[t.split()[-1]]}
    return None


NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
                "forty-five": 45, "sixty": 60, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
                "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "fifty": 50, "ninety": 90}
CLOCK = r"(\d{1,2}(?::\d{2})?\s*(?:am|pm|a m|p m)?|noon|midnight)"


def parse_extras(text: str):
    """Notes, sums, focus timer, coin, dice, jokes and "say that again". Uses the original
    words so a note keeps its commas and a sum keeps its decimal points."""
    import extras
    raw = re.sub(rf"^\s*(hey )?{CALLED}[\s,.!?]*", "", text.strip(), flags=re.IGNORECASE).strip(" .!?")
    raw = re.sub(r"^(?:please |(?:can|could) you )+", "", raw, flags=re.IGNORECASE)
    low = raw.lower()
    import todo
    task = todo.parse(raw)
    if task:
        return task
    import agenda
    event = agenda.parse(raw)
    if event:
        return event
    m = re.fullmatch(r"(?:take|make|add|write)(?: down)?(?: a)? note(?: that| saying| to)?[\s,:]+(.+)|note down(?: that)?[\s,:]+(.+)|note\s*[:,]\s*(.+)|(?:jot|write) down(?: that)?[\s,:]+(.+)",
                     raw, re.IGNORECASE)
    if m:
        return {"type": "note", "do": "add", "text": next(g for g in m.groups() if g)}
    if re.fullmatch(r"(read|show|tell me|what are)( me)?( all)?( my| the)? notes|(read|show)( me)?( my| the)? note", low):
        return {"type": "note", "do": "read"}
    if re.fullmatch(r"(delete|remove)( my| the)? last note|(delete|remove) (that|this|the)( last)? note", low):
        return {"type": "note", "do": "delete_last"}
    if re.fullmatch(r"(delete|clear|remove) all( my| the)? notes", low):
        return {"type": "note", "do": "delete_all"}
    if re.fullmatch(r"(delete|clear|remove)( my| the)? notes", low):     # which ones? Ask, don't guess
        return {"type": "answer", "text": "Say: delete my last note, or delete all my notes."}
    if re.fullmatch(r"(say (that|it) again|repeat( that)?|what did you (just )?say|pardon|come again)", low):
        return {"type": "repeat"}
    m = re.fullmatch(r"focus for (\d{1,3}) minutes?", low)
    if m:
        return {"type": "focus", "minutes": max(1, min(180, int(m.group(1))))}
    m = re.fullmatch(r"(?:start|begin|set)(?: a| the| my)?(?: (\d{1,3}).?minute)? focus(?: session| timer| time)?"
                     r"(?: for (\d{1,3}) minutes?)?", low)
    if m:
        return {"type": "focus", "minutes": max(1, min(180, int(m.group(1) or m.group(2) or 25)))}
    m = re.fullmatch(r"(?:(?:start|begin|set)(?: a| the| my)? )?(?:(\d{1,3}).?minute )?pomodoro(?: session| timer| method| mode)?"
                     r"(?: for (\d{1,3}) minutes?)?", low)
    if m:
        return {"type": "pomodoro", "minutes": max(1, min(90, int(m.group(1) or m.group(2) or 25)))}
    if re.fullmatch(r"(flip|toss)( a)? coin|heads or tails", low):
        return {"type": "fun", "what": "coin"}
    if re.fullmatch(r"roll( a| the)? (dice|die)", low):
        return {"type": "fun", "what": "dice"}
    if re.fullmatch(r"(tell me|say)( me)?( a| another)? (joke|something funny)|make me laugh|(?:a |another )?joke", low):
        return {"type": "fun", "what": "joke"}
    m = re.fullmatch(rf"(?:(?:hey )?{CALLED}[\s,.!]+)?(?:please |(?:can|could) you )*(?:type|dictate)(?: this| the words)?[\s,:]+"
                     r"(?!(?:of|checking|safety|hints?|errors?|inference|systems?|one|two|1|2)\b)(.+)", text.strip(), re.IGNORECASE)
    if m:
        return {"type": "dictate", "text": m.group(1)}
    m = re.fullmatch(r"(?:talk|speak)(?: a bit| a little)? (slower|faster|louder|quieter|softer)", low)
    if m:
        return {"type": "voice", "change": m.group(1)}
    m = re.fullmatch(r"(?:change|switch|set)(?: your| the)? voice to (\w+)|use (?:the )?(\w+)(?:'s)? voice", low)
    if m:
        return {"type": "voice", "name": m.group(1) or m.group(2)}
    m = re.fullmatch(r"(?:do a |do the )?(dance|spin|jump|somersault|flip|wave|stretch|swim|celebrate)(?: for me| hello| goodbye| at me)?|(?:eat|have)(?: some| your)? (lettuce)|feed the turtle", low)
    if m:
        trick = "eat" if "lettuce" in low or "feed" in low else {"somersault": "spin", "flip": "spin"}.get(m.group(1), m.group(1))
        return {"type": "mascot", "do": trick}
    if re.fullmatch(r"(walk around|go (for a )?walk|take a walk|start walking)", low):
        return {"type": "mascot", "do": "walk_on"}
    if re.fullmatch(r"(stop walking|stay still|stay (right )?there|don't move|sit still)", low):
        return {"type": "mascot", "do": "walk_off"}
    sum_text = re.sub(r"^(what(?:'s| is)|how much is|calculate|work out)\s+", "", low)
    answer = extras.calculate(sum_text)
    if answer is not None:
        return {"type": "answer", "text": answer if answer.endswith(".") else f"That's {answer}."}
    return None


def change_voice(action) -> str:
    """"Talk slower", "use Ryan's voice": saved like a choice in Settings."""
    import settings
    changed = {}
    if action.get("name"):
        wanted = str(action["name"]).lower()
        from voice import installed_voices
        voices = installed_voices()
        wanted = "butler" if wanted == "jarvis" else wanted
        found = [v for v in voices if f"-{wanted}-" in v.lower()]
        if not found:
            have = ", ".join(v.split("-")[1] for v in voices if "libritts" not in v)
            return f"I don't have that voice. I have {have}."
        changed["PIPER_VOICE"] = found[0]
    change = action.get("change")
    if change in ("slower", "faster"):            # SPEAKING_RATE: above 1 is slower
        rate = config.SPEAKING_RATE * (1.15 if change == "slower" else 0.87)
        changed["SPEAKING_RATE"] = round(min(1.5, max(0.65, rate)), 3)
    elif change in ("louder", "quieter", "softer"):
        volume = config.SPEAKING_VOLUME + (0.2 if change == "louder" else -0.2)
        changed["SPEAKING_VOLUME"] = round(min(1.0, max(0.1, volume)), 2)
    if not changed:
        return "I didn't catch that."
    if all(getattr(config, key) == value for key, value in changed.items()):
        return "That's as far as I can go."
    settings.save(changed)
    for key, value in changed.items():
        setattr(config, key, value)
    hook = UI_HOOKS.get("voice")
    if hook and ("PIPER_VOICE" in changed or "SPEAKING_RATE" in changed):
        hook()
    return "Okay. How's this?"


# "My city is beautiful" is not an address.
NOT_CITIES = set("""a an the very so really quite beautiful nice lovely great good bad big small huge tiny
    busy quiet boring amazing clean dirty cold hot warm rainy sunny expensive cheap crowded far near in on not my
    full known famous where here there""".split())


def parse_timed_routine(t: str):
    """"Start study mode every day at 7 pm", "stop the timed study mode"."""
    import routines
    known = "|".join(map(re.escape, routines.load()))
    daily = r"(?:every ?day|daily|every (?P<part>morning|evening|night))"
    stop = r"(?:stop|cancel|remove|turn off)"
    m = (re.fullmatch(rf"{stop}(?: the| my)? (?:timed|daily)(?: the| my)? (?P<name>{known}) mode", t)
         or re.fullmatch(rf"{stop}(?: the| my)? (?P<name>{known}) mode (?:every ?day|daily)", t))
    if m:
        return {"type": "routine_timer", "do": "stop", "name": m["name"]}
    start = rf"(?:(?:start|activate|turn on|run|set|schedule) )?(?:my |the )?(?P<name>{known}) mode"
    at = r"at (?P<hour>\d{1,2})(?::(?P<minute>\d\d))? ?(?P<ampm>[ap]\.? ?m\.?)?"
    words = _plain_times(t)
    m = re.fullmatch(rf"{start} {daily} {at}", words) or re.fullmatch(rf"{start} {at} {daily}", words)
    if not m:
        return None
    hour, minute = int(m["hour"]), int(m["minute"] or 0)
    ampm = m["ampm"][0] if m["ampm"] else {"morning": "a", "evening": "p", "night": "p"}.get(m["part"])
    if hour > 23 or minute > 59:
        return None
    if not ampm and 1 <= hour <= 12:
        return {"type": "answer", "text": f"Morning or evening? Say: start {m['name']} mode every day at {hour} pm."}
    if ampm and hour <= 12:
        hour = hour % 12 + (12 if ampm == "p" else 0)
    return {"type": "routine_timer", "do": "set", "name": m["name"], "at": f"{hour:02d}:{minute:02d}"}


def parse_lab(t: str):
    """The practice lab: a weak website on this laptop to learn how attacks work. Hints and flags only while it is open."""
    import lab
    t = re.sub(r"\s+", " ", t).strip(" .!?")
    if re.fullmatch(r"(?:please )?(?:start|open|launch|begin|run|set up)(?: up)?(?: the| my)? (?:(?:practice|hacking|security|training) )?lab", t) \
            or re.fullmatch(r"(?:please )?(?:let'?s |i want to )?(?:practise|practice) (?:hacking|security|ethical hacking)", t):
        return {"type": "lab", "do": "start"}
    if re.fullmatch(r"(?:please )?(?:stop|close|shut down|end|turn off)(?: the| my)? (?:(?:practice|hacking|security|training) )?lab", t):
        return {"type": "lab", "do": "stop"}
    if not lab.active():
        return None
    if re.fullmatch(r"(?:(?:what(?:'s| is)|repeat|tell me|read|say) )?(?:the |my )?(?:next |current |lab )?task(?: again)?|what do i (?:do|need to do)(?: now)?|next task", t):
        return {"type": "lab", "do": "task"}
    if re.fullmatch(r"(?:(?:give|tell) me )?(?:a |another |the next )?(?:hint|clue)(?: please)?|i(?:'m| am) stuck|help me with (?:the|this) task", t):
        return {"type": "lab", "do": "hint"}
    m = re.fullmatch(r"(?:(?:i )?(?:found|got) )?(?:the |my |a )?(?:flag|answer)(?: is| was)?:? (.{3,80})|(?:flag|answer):? (.{3,80})", t)
    if m:
        return {"type": "lab", "do": "flag", "text": m.group(1) or m.group(2)}
    if re.fullmatch(r"(?:explain|tell me|what is|what's|show me)(?: me)? (?:the |how to |how do i )?(?:fix|fixed)(?: it)?|how (?:do i|can i|to) fix (?:it|this|that)", t):
        return {"type": "lab", "do": "fix"}
    if re.fullmatch(r"(?:start|begin) (?:over|again)(?: in the lab)?|restart the (?:practice )?lab", t):
        return {"type": "lab", "do": "restart"}
    return None


def parse_daily(t: str):
    """Routines ("work mode"), the morning briefing, the weather and your city."""
    import routines
    t = re.sub(r"\b(please|for me)\b", "", t)
    t = re.sub(r"^(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you )?", "", re.sub(r"\s+", " ", t).strip()).strip()
    timed = parse_timed_routine(t)
    if timed:
        return timed
    m = re.fullmatch(r"(?:(?:start|activate|turn on|switch to|go to) )?(?:my |the )?([a-z]+) mode", t)
    if m and m.group(1) in routines.load():
        return {"type": "routine", "name": m.group(1)}
    if re.fullmatch(rf"good morning( {CALLED})?|brief me|((give|tell) me )?(my |the )?(morning |daily )?briefing", t):
        return {"type": "briefing"}
    m = re.fullmatch(r"(?:my city is|set my city to) ([^\W\d_](?:[^\W\d_]|[ .'-]){1,50})", t)
    if m and m.group(1).split()[0] not in NOT_CITIES:
        return {"type": "city", "name": m.group(1).strip().title()}
    job = parse_lab(t)
    if job:
        return job
    m = re.fullmatch(r"(?:(?:give|tell|read) me )?(?:the |some |any )?(?:(?:latest|newest|top|today'?s) )?(?:(cyber ?security|security|hacking|cyber|tech|technology) )"
                     r"(?:news|headlines)(?: (?:today|please))?|(?:what(?:'s| is) )?(?:the )?(?:latest )?(?:(cyber ?security|security|hacking|tech|technology) )news", t)
    if m:
        return {"type": "news", "topic": "tech" if re.search(r"tech", t) else "cybersecurity"}
    if re.fullmatch(r"(?:what(?:'s| is) )?(?:filling|using|taking(?: up)?|eating)(?: up)? (?:my )?(?:disk|storage|hard drive|drive)(?: space)?"
                    r"|how much (?:disk |storage |free )?space (?:do i have|is left|have i (?:got|left))(?: left)?"
                    r"|(?:disk|storage) space|(?:check|show) (?:my )?(?:disk|storage)(?: space)?", t):
        return {"type": "disk"}
    if re.fullmatch(r"how (?:long|much|many minutes) (?:did|have) i (?:focus|focused|study|studied|work|worked)"
                    r"(?: for)?(?: this week| today| lately)?|(?:my )?focus time(?: this week)?", t):
        return {"type": "focus_week"}
    if config.WEATHER_CITY and re.fullmatch(r"(what's|what is|how's|how is|tell me)( the)? weather( like)?( today| now)?", t):
        return {"type": "weather"}
    return None


def parse_pc(t: str):
    """Battery, lock, screenshot, closing an app and showing the mascot. Only clear requests count."""
    t = re.sub(r"\b(please|for me|right now)\b", "", t)
    t = re.sub(r"^(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you )?", "", re.sub(r"\s+", " ", t).strip()).strip()
    if re.fullmatch(r"(how much battery( do i have)?( (is )?left)?|(what's|what is|check)( my| the)? battery( level| percentage)?|"
                    r"(my )?battery( level| percentage| status)?)", t):
        return {"type": "laptop", "do": "battery"}
    if re.fullmatch(r"(turn off|shut ?down|switch off|power off|restart|reboot)( my| the)? (laptop|computer|pc)", t):
        return {"type": "answer", "text": "I don't turn the laptop off, so you can't lose work by accident. I can lock it."}
    if re.fullmatch(r"lock( down)?( my| the)? (laptop|computer|pc|screen)|lock it", t):
        return {"type": "laptop", "do": "lock"}
    shot = r"(?:screen ?shot|screw ?shot|screen ?shut)"
    m = re.fullmatch(rf"(?:open|show)(?: me)?(?: that| the| my)?(?: last| latest| recent)?(?: taken)? ?{shot}(s)?( folder)?", t)
    if m:
        return {"type": "laptop", "do": "open_screenshot", "value": "folder" if m.group(1) or m.group(2) else "last"}
    if re.fullmatch(rf"(close|hide)( the| your| {CALLED}'?s?)? windows?", t):
        return {"type": "own_windows"}
    if re.fullmatch(r"(close|minimi[sz]e|hide)( all( of)?( the| my)?)? (everything|all windows)|minimi[sz]e( all)?( of)?( the| my)? windows|"
                    r"(close|minimi[sz]e) all|show( me)?( the| my)? desktop", t):
        return {"type": "laptop", "do": "show_desktop"}
    if re.fullmatch(rf"(take|capture|grab)( me)?( a| the)? ({shot}|picture of (my|the) screen)|{shot}|(?:capture|grab|snap)(?: the| my)? screen", t):
        return {"type": "laptop", "do": "screenshot"}
    m = re.fullmatch(r"(show|hide|close|open|bring back)( me)?( the| my| your)? (mascot|pet|little turtle)", t)
    if m:
        return {"type": "mascot", "show": m.group(1) not in ("hide", "close")}
    m = re.fullmatch(r"(?:close|quit|exit)(?: the| my)? (.+?)(?: app| window)?", t)
    if m and (m.group(1) in pc.PROGRAMS or _installed(m.group(1))):
        return {"type": "close_app", "name": m.group(1)}
    return None


WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
HOURS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12}
UNIT = r"(?:minutes?|mins?|hours?|hrs?|seconds?|secs?)"


def _plain_times(t: str) -> str:
    """'half past seven' -> '7:30', 'quarter to 8' -> '7:45', '7 30' -> '7:30', '2 and a half hours' -> '2.5 hours'."""
    hour = r"(\d{1,2}|" + "|".join(HOURS) + ")"

    def clock(m):
        h = HOURS.get(m.group(2)) or int(m.group(2))
        if m.group(1) == "quarter to":
            return f"{(h - 2) % 12 + 1}:45"
        return f"{h}:{'30' if m.group(1) == 'half past' else '15'}"

    t = re.sub(rf"\b(half past|quarter past|quarter to) {hour}\b", clock, t)
    # "twenty five minutes" -> "25 minutes"
    small = "|".join(list(HOURS)[:9])
    t = re.sub(rf"\b(twenty|thirty|forty|fifty)[ -]({small})(?=[ -]{UNIT})",
               lambda m: str(NUMBER_WORDS[m.group(1)] + HOURS[m.group(2)]), t)
    # "twenty past seven" -> "7:20", "ten to eight" -> "7:50"
    fives = {"five": 5, "ten": 10, "twenty": 20, "twenty five": 25, "twenty-five": 25, "5": 5, "10": 10, "20": 20, "25": 25}
    some = "|".join(sorted(fives, key=len, reverse=True))

    def near(m):
        h, minutes = HOURS.get(m.group(4)) or int(m.group(4)), fives[m.group(2)]
        if not 1 <= h <= 23:
            return m.group(0)
        return f"{m.group(1)} {h}:{minutes:02}" if m.group(3) == "past" else f"{m.group(1)} {(h - 2) % 12 + 1 if h <= 12 else h - 1}:{60 - minutes}"

    ends = r"(?= *$| to [a-z]| (?:am|pm|a m|p m|in the|at night|tonight|tomorrow|please)\b)"
    t = re.sub(rf"\b(at|for|alarm) ({some})(?: minutes)? (past) {hour}\b", near, t)
    t = re.sub(rf"\b(at|for|alarm) ({some})(?: minutes)? (to) {hour}{ends}", near, t)
    # "at seven thirty" -> "at 7:30"
    parts = {"oh five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "thirty five": 35,
             "forty": 40, "forty five": 45, "fifty": 50, "fifty five": 55}
    t = re.sub(rf"\b(at|for|alarm) {hour} ({'|'.join(sorted(parts, key=len, reverse=True))})\b(?! ?{UNIT})",
               lambda m: f"{m.group(1)} {HOURS.get(m.group(2)) or m.group(2)}:{parts[m.group(3)]:02}", t)
    # "an hour and a half" -> "1.5 hours"
    t = re.sub(rf"\b(an?|\d+|{'|'.join(HOURS)}) (hour|minute)s? and a half\b",
               lambda m: f"{(NUMBER_WORDS.get(m.group(1)) or int(m.group(1))) + 0.5} {m.group(2)}s", t)
    # "at five pm", "alarm seven in the morning", "wake me up at seven": hour words become digits
    suffix = r"(a m|p m|am|pm|o'?clock|in the morning|in the afternoon|in the evening|at night|tonight)"
    t = re.sub(rf"\b(at|for|alarm|by) ({'|'.join(HOURS)})(?: {suffix})?(?= *$| to\b| and\b| *{suffix}|\b)(?! ?{UNIT})",
               lambda m: f"{m.group(1)} {HOURS[m.group(2)]}" + {"in the morning": " am", "in the afternoon": " pm",
                                                               "in the evening": " pm", "at night": " pm", "tonight": " pm",
                                                               "a m": " am", "p m": " pm", "am": " am", "pm": " pm"}.get(m.group(3) or "", ""),
               t)
    t = re.sub(r"\b(at|for) (\d{1,2}) ([0-5]\d)\b(?! ?" + UNIT + ")", r"\1 \2:\3", t)
    t = re.sub(r"\b(\d+|" + "|".join(HOURS) + rf") and a half ({UNIT})",
               lambda m: f"{(HOURS.get(m.group(1)) or int(m.group(1))) + 0.5} {m.group(2)}", t)
    return t


def parse_alarm_off(t: str):
    """"Turn off the alarm", "stop all my alarms", "switch off the 5 am alarm" - and nothing longer than that."""
    m = re.fullmatch(r"(?:please |can you |could you )?(?:stop|turn off|switch off)"
                     r"((?: (?:all|of|my|the|every|daily|focus|pomodoro|\d{1,2}(?::\d\d)?(?: ?[ap]\.?m\.?)?))*)"
                     r" (alarms?|timers?|reminders?)(?: please)?[.!]?", t)
    if not m:
        # names an alarm but says more than we can be sure of: ask, and above all don't just go to sleep
        if re.match(r"(?:please |can you |could you )?(?:turn off|switch off)\b.*\balarms?\b", t) \
                and not re.search(r"\b(and|when|if|after|before|until|then)\b", t):
            return {"type": "answer", "text": 'Which alarm? Say "cancel my alarm", "cancel the 7 am alarm" or "cancel all alarms".'}
        return None
    words = m.group(1).split()
    action = {"type": "reminders", "do": "cancel", "kind": m.group(2),
              "what": " ".join(w for w in words if w != "daily")}
    if m.group(2) == "alarm" and set(words) <= {"my", "the"}:
        action["just_quiet"] = True            # right after one rang, it means "that noise", not tomorrow's
    return action


def parse_reminder_control(t: str):
    """"What are my reminders", "cancel my alarm", "cancel the stretch reminder"."""
    if re.fullmatch(r"(what are|what's|list|read|show( me)?|tell me)( all)?( of)?( my| the)? (reminders|alarms|timers)|"
                    r"(do i have|have i got) (any )?(reminders|alarms|timers)( set)?", t):
        return {"type": "reminders", "do": "list"}
    if re.fullmatch(r"how (long|much time|much longer)( is| do i have)?( (left|remaining))?"
                    r"( (on|for|until|in)( my| the)? (timer|alarm|focus( timer| session| time)?|next reminder))?", t) \
            and re.search(r"left|remaining|timer|alarm|focus|reminder|longer", t):
        return {"type": "reminders", "do": "left"}
    m = re.fullmatch(r"(?:cancel|stop|end|finish)(?: the| my)? (focus|pomodoro)(?: session| mode| time| timer)?", t)
    if m:
        return {"type": "reminders", "do": "cancel", "kind": "timers", "what": m.group(1)}
    m = re.fullmatch(r"(?:please |can you |could you )?(?:cancel|delete|remove|clear|stop)(?: (.*?))?"
                     r" ?\b(reminders?|alarms?|timers?)\b(?: (.*))?", t)
    if m:
        what = " ".join(part for part in (m.group(1), m.group(3)) if part)
        return {"type": "reminders", "do": "cancel", "kind": m.group(2), "what": what}
    return None


def plain_meridiem(t: str) -> str:
    """"5 p.m." -> "5 pm": the dots otherwise lose the p and the reminder rings at the wrong time."""
    return re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", t, flags=re.IGNORECASE)


# "I said you remind me at 2 p.m., but you didn't": a complaint about a reminder, not a new one
COMPLAINT = re.compile(r"^(?:i (?:said|told you)\b|why\b)|\b(?:you (?:didn'?t|did not|never|haven'?t)|but you)\b")


def parse_reminder(t: str):
    """
    Understand reminders and alarms exactly, without the AI (small AIs are bad at clock maths):
      "remind me to stretch in 20 minutes", "set an alarm for 9 am",
      "wake me up at 7:30", "remind me at 3 pm to call mom", "set a timer for 5 minutes"
    Returns a set_reminder action, or None.
    """
    snooze = re.fullmatch(r"(?:please )?snooze(?: (?:the |my )?alarm)?(?: (?:for )?(\d{1,3}|five|ten|fifteen)(?: minutes?)?)?[.!]?", t.strip().lower())
    if snooze:
        said = snooze.group(1)
        minutes = {"five": 5, "ten": 10, "fifteen": 15}.get(said) or int(said or 10) or 10
        return {"type": "set_reminder", "text": "Wake up! It's your alarm", "minutes": minutes, "snooze": True}
    t = re.sub(r"\bping me\b", "remind me", plain_meridiem(t))
    t = re.sub(r"^(?:please )?(?:don't|do not) (?:let me forget|forget to remind me)\b", "remind me", t)
    if COMPLAINT.search(t.lower()) or not re.search(r"\b(remind\w*|alarm|timer|wake me)\b", t):
        return None
    daily = r"\b(every ?day|daily|every (morning|night|evening))\b"
    repeat = "daily" if re.search(daily, t) else None
    named = re.search(rf"\b(?:(next) |on |this )?({'|'.join(WEEKDAYS)})\b", t)
    day = "day after tomorrow" if "day after tomorrow" in t else "tomorrow" if re.search(r"\btomorrow\b", t) else None
    if named and not repeat:
        day = ("next " if named.group(1) else "") + named.group(2)
        t = t.replace(named.group(0), "")
    t = _plain_times(t)
    late = re.search(r"\b(tonight|night|evening)\b", t)
    # Take the day words out, so they don't end up inside the reminder's text.
    t = re.sub(rf"{daily}|\b((?:(?:on )?the )?day after tomorrow( (morning|evening|night))?|tomorrow( (morning|evening|night))?|tonight|today)\b", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    what = None
    m = re.search(r"\bto (?!\d)(.+?)(?= in \S+ (?:minute|min|hour|second)| at \d| for \d|$)", t)
    if m:
        what = m.group(1).strip()
    # "in 20 minutes" / "for 5 minutes" / "in an hour" / "in half an hour"
    wakes = re.search(r"alarm|wake me", t)
    name = lambda other: (f"Wake up! {what[:1].upper()}{what[1:]}" if what else "Wake up! It's your alarm") if wakes else what or other
    if "half an hour" in t:
        return {"type": "set_reminder", "text": name("Your reminder"), "minutes": 30}
    number = r"(?:\d+(?:\.\d+)?|[a-z-]+)"
    t = re.sub(rf"\b({number})[- ](minute|min|hour|hr|second|sec)s? timer\b", r"timer for \1 \2s", t)      # "a five minute timer"
    m = re.search(rf"\b(?:in|for|timer) (?:the |a |my )?({number} {UNIT}(?: (?:and )?{number} {UNIT})*)\b", t)
    if m:
        minutes = 0
        for amount, unit in re.findall(rf"({number}) ({UNIT})", m.group(1).replace(" and ", " ")):
            amount = float(amount) if amount[0].isdigit() else NUMBER_WORDS.get(amount, 0)
            minutes += amount * 60 if unit.startswith(("hour", "hr")) else amount / 60 if unit.startswith("sec") else amount
        if minutes:
            label = name("Your timer is done" if "timer" in t else "Your reminder")
            return {"type": "set_reminder", "text": label, "minutes": minutes, "timer": "timer" in t}
    # "at 9 am" / "for 7:30" / "at noon"
    m = re.search(rf"\b(?:at|for|to|on|alarm) {CLOCK}(?!\s*(?:minute|min|hour|second))", t)
    if m:
        clock = m.group(1).replace("a m", "am").replace("p m", "pm").strip()
        clock = {"noon": "12:00 pm", "midnight": "12:00 am"}.get(clock, clock)
        if late and not re.search(r"[ap]m", clock) and re.match(r"([1-9]|1[01])(:\d\d)?$", clock):
            clock += " pm"                       # "tonight at 9" means 9 in the evening
        if _parse_clock_time(clock):
            label = name("Your reminder")
            found = {"type": "set_reminder", "text": label, "at": clock}
            if repeat:
                found["repeat"] = repeat
            if day:
                found["day"] = day
            return found
    return None


# ------------------------------------------------------------------ run what the brain asked for
def _say_duration(minutes: float) -> str:
    if minutes < 1:
        return f"{round(minutes * 60)} seconds"
    if minutes >= 60 and minutes % 60 == 0:
        hours = int(minutes // 60)
        return f"{hours} hour" + ("s" if hours > 1 else "")
    minutes = round(minutes)
    return f"{minutes} minute" + ("s" if minutes != 1 else "")


# main.py fills this in: things only the window side can do (like opening the dashboard).
UI_HOOKS = {}


def _alarm_just_rang() -> bool:
    import missed
    return any("alarm" in i["text"].lower() and time.time() - i["at"] < 15 * 60 for i in missed.load())


def run_actions(actions, reminders: Reminders):
    """
    Carry out the actions from the brain's reply.
    Returns (sentences to say, should_sleep, replace_reply).
    replace_reply is True when the sentences should be said INSTEAD of the brain's own
    words (e.g. "I'll remind you at 3:30 PM" is more precise than the AI's guess).
    """
    notes, sleep, replace = [], False, False
    for action in actions or []:
        if not isinstance(action, dict):
            continue
        kind = action.get("type")
        try:
            if kind == "open_app" and action.get("name"):
                result = open_app(str(action["name"]))
                if result.startswith("Sorry"):
                    notes.append(result)
                    replace = True
            elif kind == "open_website" and action.get("url"):
                result = open_website(str(action["url"]))
                if result.startswith("Sorry"):
                    notes.append(result)
                    replace = True
            elif kind == "set_reminder" and action.get("text"):
                at, day = (str(action[k]) if action.get(k) else None for k in ("at", "day"))   # an AI may send numbers
                result = reminders.add(str(action["text"]), action.get("minutes"), at, action.get("repeat"), day)
                if action.get("snooze") and not result.startswith("Sorry"):
                    reminders.mark_snoozed()
                if action.get("timer") and action.get("minutes") and not result.startswith("Sorry"):
                    result = f"Timer set for {_say_duration(float(action['minutes']))}."
                notes.append(result)
                replace = True
            elif kind == "note":
                import extras
                do = action.get("do")
                notes.append(extras.add_note(action.get("text", "")) if do == "add" else
                             extras.read_notes() if do == "read" else
                             extras.delete_notes(last_only=do == "delete_last") if do in ("delete_last", "delete_all")
                             else "I didn't catch that.")
                replace = True
            elif kind == "todo":
                import todo
                if action.get("do") == "show" and UI_HOOKS.get("widget"):
                    UI_HOOKS["widget"]("todo", True)
                notes.append(todo.run(action))
                if notes[-1].startswith("Well done!") and UI_HOOKS.get("trick"):
                    UI_HOOKS["trick"]("celebrate")
                replace = True
            elif kind == "calendar":
                import agenda
                notes.append(agenda.run(action, reminders))
                replace = True
            elif kind == "file":
                import files
                notes.append(files.run(action))
                replace = True
            elif kind == "answer":
                notes.append(str(action.get("text", "")))
                replace = True
            elif kind == "fun":
                import extras
                notes.append(extras.fun(str(action.get("what"))))
                replace = True
            elif kind == "focus":
                try:
                    minutes = max(1, min(180, int(action.get("minutes") or 25)))
                except (TypeError, ValueError, OverflowError):
                    minutes = 25
                reminders.start_timer("Focus time is over. Take a short break", minutes, focus=minutes)
                notes.append(f"Focus mode: {minutes} minutes. I'll tell you when it's over.")
                replace = True
            elif kind == "pomodoro":
                try:
                    minutes = max(1, min(90, int(action.get("minutes") or 25)))
                except (TypeError, ValueError, OverflowError):
                    minutes = 25
                reminders.start_timer("Pomodoro focus", minutes, pomodoro={"round": 1, "work": minutes, "phase": "focus"})
                notes.append(f"Pomodoro started. Round 1 of {ROUNDS}: {minutes} minutes of focus, then a {SHORT_BREAK} minute break.")
                replace = True
            elif kind == "dictate":
                problem = pc.type_text(action.get("text", ""))
                if problem:
                    notes.append(problem)
                replace = True
            elif kind == "voice":
                notes.append(change_voice(action))
                replace = True
            elif kind == "routine_timer":
                name = str(action.get("name"))
                notes.append(reminders.stop_routine(name) if action.get("do") == "stop"
                             else reminders.add_routine(name, str(action.get("at"))))
                replace = True
            elif kind == "routine":
                import routines
                name = str(action.get("name"))
                steps = routines.load().get(name)
                if not steps:
                    notes.append("I don't have that routine.")
                else:
                    said, quiet, _ = run_actions(steps, reminders)
                    sleep = sleep or quiet
                    notes.append(f"{name.title()} mode is ready.")
                    notes.extend(n for n in said if n.startswith("Sorry"))
                replace = True
            elif kind == "briefing":
                import briefing
                notes.append(briefing.text(reminders))
                replace = True
            elif kind == "tutor":
                import tutor
                notes.append(tutor.lesson(str(action.get("topic") or "")))
                replace = True
            elif kind == "lab":
                import lab
                session, do = lab.session(), action.get("do")
                notes.append({"start": session.start, "stop": session.stop, "task": session.task, "hint": session.hint,
                              "fix": session.fix, "restart": session.restart}.get(do, lambda: session.answer(str(action.get("text", ""))))())
                replace = True
            elif kind == "selfcheck":
                import selfcheck
                import brain
                hook = UI_HOOKS.get("selfcheck")
                notes.append(selfcheck.report(hook() if hook else {"online": brain.internet_available()}))
            elif kind == "click":
                import clicker
                notes.append(clicker.run(action))
                replace = True
            elif kind == "habits":
                import habits
                notes.append(habits.describe(str(action.get("part") or "")))
            elif kind == "nudges":
                import proactive
                notes.append(proactive.switch(action.get("on") is True))
            elif kind == "missed":
                import missed
                notes.append(missed.describe())
            elif kind == "news":
                import news
                notes.append(news.headlines(action.get("topic") if action.get("topic") in news.TOPICS else "cybersecurity"))
                replace = True
            elif kind == "disk":
                import disk
                notes.append(disk.report())
                replace = True
            elif kind == "focus_week":
                notes.append(focus_summary())
                replace = True
            elif kind == "weather":
                import briefing
                notes.append(briefing.weather() or "Tell me your city first: say, my city is, and the name.")
                replace = True
            elif kind == "city" and action.get("name"):
                import settings
                settings.save({"WEATHER_CITY": str(action["name"])})
                config.WEATHER_CITY = str(action["name"])
                notes.append(f"Okay, I'll give you the weather for {action['name']}.")
                replace = True
            elif kind == "own_windows":
                for name, args in (("dashboard", (False,)), ("widget", ("all", False))):
                    hook = UI_HOOKS.get(name)
                    if hook:
                        hook(*args)
                notes.append("I closed my windows. For another app, say close and its name.")
                replace = True
            elif kind == "close_app" and action.get("name"):
                notes.append(pc.close_app(str(action["name"])))
                replace = True
            elif kind == "mascot" and action.get("do"):
                do = str(action["do"])
                if do in ("walk_on", "walk_off"):
                    import settings
                    config.MASCOT_WALKS = do == "walk_on"
                    settings.save({"MASCOT_WALKS": config.MASCOT_WALKS})
                    notes.append("Okay, I'll walk around." if config.MASCOT_WALKS else "Okay, I'll stay put.")
                else:
                    hook = UI_HOOKS.get("trick")
                    if hook:
                        hook(do)
                    notes.append({"dance": "Watch this!", "spin": "Wheee!", "jump": "Hup!",
                                  "eat": "Yum, lettuce.", "wave": "Hello there!", "swim": "Splash!", "celebrate": "Hooray!",
                                  "stretch": "Ahh, that's better."}.get(do, "Okay."))
                replace = True
            elif kind == "mascot":
                hook = UI_HOOKS.get("mascot")
                if hook:
                    hook(bool(action.get("show", True)))
                notes.append("Here I am!" if action.get("show", True) else "Okay, hiding.")
                replace = True
            elif kind == "reminders":
                if action.get("do") == "cancel" and action.get("just_quiet") and (
                        _alarm_just_rang() or any(r.get("snoozed") for r in reminders.items)):
                    notes.append(reminders.quiet())
                elif action.get("do") == "cancel":
                    notes.append(reminders.cancel(str(action.get("kind") or "reminder"), str(action.get("what") or "")))
                elif action.get("do") == "left":
                    notes.append(reminders.time_left())
                else:
                    listed = reminders.describe()
                    notes.append("You have no reminders." if listed == "none" else f"Your reminders: {listed}.")
                replace = True
            elif kind == "play_music":
                notes.append(media.play_music(str(action.get("query") or ""), str(action.get("app") or "spotify")))
                replace = sleep = True          # go quiet: otherwise Turtle would "hear" the song
            elif kind == "media" and action.get("key"):
                key = str(action["key"])
                if key == "play_pause_off":     # pause only if something is playing in Spotify
                    if media.spotify_title() is None or media.spotify_playing():
                        media.media_key("play_pause")
                    notes.append("Paused.")
                elif key in media.KEYS:
                    media.media_key(key, times=5 if key.startswith("volume") else 1)
                    notes.append({"next": "Next song.", "previous": "Previous song.", "volume_up": "Louder.",
                                  "volume_down": "Quieter.", "mute": "Muted."}.get(key, "Done."))
                replace = sleep = True
            elif kind == "remember":
                import memory
                memory.add_fact(str(action.get("fact", "")))
            elif kind == "widget":
                hook = UI_HOOKS.get("widget")
                what = str(action.get("kind") or "all")
                if hook:
                    hook(what, bool(action.get("show", True)))
                notes.append(f"Here's your {'to-do' if what == 'todo' else what} widget." if action.get("show", True) else "Widgets closed.")
                replace = True
            elif kind == "dashboard":
                hook = UI_HOOKS.get("dashboard")
                if hook:
                    hook(bool(action.get("show", True)))
                if action.get("show", True):
                    import sysstats
                    notes.append(sysstats.quick_summary())
                else:
                    notes.append("Closed.")
                replace = True
            elif kind == "laptop":
                import laptop
                do, value = action.get("do"), action.get("value")
                if do == "battery":
                    notes.append(pc.battery())
                elif do == "lock":
                    notes.append(pc.lock())
                elif do == "open_screenshot":
                    notes.append(pc.open_screenshot(value == "folder"))
                elif do == "show_desktop":
                    notes.append(pc.show_desktop())
                elif do == "screenshot":
                    notes.append(pc.screenshot())
                elif do == "mode":
                    notes.append(laptop.set_performance_mode(str(value)))
                elif do == "settings":
                    hook = UI_HOOKS.get("settings")
                    if hook:
                        hook()
                    notes.append("Here are my settings.")
                    replace = True
                elif do == "keyboard_colour":
                    notes.append(laptop.keyboard_colour(str(value)) if value != "ask"
                                 else "Which colour? For example red, blue, green, purple, pink, white or rainbow.")
                elif do == "keyboard_effect":
                    notes.append(laptop.keyboard_effect(str(value)))
                elif do == "keyboard":
                    notes.append(laptop.keyboard_light(int(value)))
                elif do == "brightness":
                    notes.append(laptop.set_brightness(max(10, int(value))))      # never an almost black screen
                elif do == "brightness_change":
                    notes.append(laptop.change_brightness(int(value)))
                elif do == "volume":
                    notes.append(laptop.set_volume(int(value)))
                elif do == "mute":
                    notes.append(laptop.mute())
                else:                                    # the AI made something up, like "turn off"
                    notes.append("I can't do that one yet.")
                replace = True
            elif kind == "google_search" and action.get("query"):
                notes.append(media.google(str(action["query"])))
                replace = True
            elif kind == "youtube_search" and action.get("query"):
                notes.append(media.youtube(str(action["query"])))
                replace = True
            elif kind == "clear_reminders":
                notes.append(reminders.clear())
            elif kind == "telegram" and str(action.get("do")).startswith("contact_"):
                hook = UI_HOOKS.get("contact")
                notes.append(hook(dict(action)) if hook else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "telegram" and action.get("do") in ("send_file", "screenshot", "files_on", "files_off"):
                hook = UI_HOOKS.get("phone_file")
                notes.append(hook(str(action["do"]), str(action.get("query") or "")) if hook else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "telegram" and action.get("do") == "message":
                hook = UI_HOOKS.get("phone_message")
                notes.append(hook(str(action.get("say") or "")) if hook else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "telegram" and action.get("do") == "call":
                hook = UI_HOOKS.get("phone_call")
                notes.append(hook(str(action.get("say") or "")) if hook else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "telegram":
                hook = UI_HOOKS.get("telegram")
                notes.append(hook(str(action.get("do"))) if hook else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "sleep":
                sleep = True
        except Exception as error:
            log.exception("The action %r failed: %s", kind, error)
            notes.append("Sorry, that didn't work.")
    return notes, sleep, replace


if __name__ == "__main__":
    print("Time:", now_text())
    print("Quick reply to 'what time is it':", quick_reply("what time is it"))
    print("Quick reply to 'open notion':", quick_reply("open notion"))
    print("Search 'Python programming language':\n" + web_search("Python programming language", 3))
    r = Reminders(config.DATA_DIR / "test_reminders.json")
    print(r.add("stretch", minutes=0.01))
    print(r.add("call mom", at="3:30 pm"))
    time.sleep(1)
    print("Due now:", r.pop_due())
    print("Upcoming:", r.describe())
    (config.DATA_DIR / "test_reminders.json").unlink()
    print("Opening a website in your browser...")
    print(open_website("duckduckgo.com"))
