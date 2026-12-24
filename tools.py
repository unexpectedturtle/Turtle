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

    import online
    try:
        results = online.within(config.ONLINE_SECONDS, lambda: list(DDGS().text(query, max_results=max_results)))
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
def _length_in(what: str):
    """"The 10 minute": (10, "the "), or None."""
    m = re.search(rf"\b({_NUMBER})[ -]?(hour|minute|min|second|sec)s?\b", what.lower())
    return (_minutes(f"{m[1]} {m[2]}s"), what[:m.start()] + what[m.end():]) if m else None


def _so_long(timer: dict, minutes: float) -> bool:
    """Whether this is the timer of so many minutes. One that was made longer after a few seconds is not exact."""
    return abs(timer.get("length", -99) - minutes) < (0.45 if minutes >= 2 else 0.01)


def _is_reminder(item) -> bool:
    return (isinstance(item, dict) and isinstance(item.get("text"), str) and isinstance(item.get("repeat", ""), str)
            and isinstance(item.get("due"), (int, float)) and 0 < item["due"] < 4e9 and isinstance(item.get("length", 0), (int, float))
            and ("pomodoro" not in item or _is_pomodoro(item["pomodoro"])))


def _is_pomodoro(state) -> bool:
    return isinstance(state, dict) and type(state.get("round")) is int and type(state.get("work")) is int and isinstance(state.get("phase"), str)


ROUTINE_LATE = 30 * 60          # seconds


def say_past(stamp: float) -> str:
    """When something was due: '5:00 PM', 'yesterday at 5:00 PM', 'Monday at ...' or 'Monday, December 14 at ...'."""
    when = dt.datetime.fromtimestamp(stamp)
    days = (dt.date.today() - when.date()).days
    day = "" if days <= 0 else "yesterday at " if days == 1 else f"{when:%A} at " if days < 7 else f"{when:%A, %B} {when.day} at "
    return day + when.strftime("%I:%M %p").lstrip("0")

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
    store.try_write_json(path, days)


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


# how a reminder can come back: the days of the week it rings on, and how to say it
MONTH_NAMES = "january|february|march|april|may|june|july|august|september|october|november|december"
REPEATS = {"daily": (range(7), "every day"), "weekdays": (range(5), "every weekday"),
           "weekends": ((5, 6), "every Saturday and Sunday"), "weekly": (range(7), "every week")}


def _next_time(when: dt.datetime, repeat: str) -> dt.datetime:
    """When a repeating reminder rings: at `when`, or the first of the following days that is right and not over."""
    while when.timestamp() <= time.time() or when.weekday() not in REPEATS[repeat][0]:
        when += dt.timedelta(days=7 if repeat == "weekly" else 1)
    return when


def _asked_for(item) -> dt.datetime:
    """The day a repeating reminder rang, at the time you asked for. When the clocks go forward, 3:30 rings at 4:30 that night."""
    rang = dt.datetime.fromtimestamp(item["due"])
    try:
        return dt.datetime.combine(rang.date(), dt.time.fromisoformat(item["clock"]))
    except (KeyError, TypeError, ValueError):            # saved before Turtle kept "clock"
        return rang


def _on_day(day: str, clock: dt.time):
    """'tomorrow', 'next friday' or '2026-12-25' at that time, or None if that is no day."""
    today, day = dt.date.today(), day.strip().lower()
    if day in ("tomorrow", "day after tomorrow"):
        return dt.datetime.combine(today + dt.timedelta(days=1 if day == "tomorrow" else 2), clock)
    if day.split()[-1:] and day.split()[-1] in WEEKDAYS:
        ahead = (WEEKDAYS.index(day.split()[-1]) - today.weekday()) % 7
        if ahead == 0 and (day.startswith("next") or dt.datetime.combine(today, clock) <= dt.datetime.now()):
            ahead = 7
        return dt.datetime.combine(today + dt.timedelta(days=ahead), clock)
    try:
        date = dt.date.fromisoformat(day)
    except ValueError:                           # "december 25" or "friday morning", from an AI
        import agenda
        date = agenda.when_in(day)[0] or agenda.date_in(f"on {day}")[0]                 # "christmas"
    return dt.datetime.combine(date, clock) if date else None


def _say_when(when: dt.datetime) -> str:
    """'at 7:00 AM', 'tomorrow at 7:00 AM', 'on Friday at ...' or 'on Friday, January 8 at ...'."""
    ahead = (when.date() - dt.date.today()).days
    day = "" if ahead == 0 else "tomorrow " if ahead == 1 else f"on {when:%A} " if ahead < 7 else f"on {when:%A, %B} {when.day}{f', {when.year}' if ahead > 330 else ''} "
    return f"{day}at {when.strftime('%I:%M %p').lstrip('0')}"


def _has_word(text: str, word: str) -> bool:
    """Is this word in it? "pill" is in "take pills" and "C++" in "study C++", but "Tom" is not in "tomatoes"."""
    text = text.lower()
    found = {w.strip(".,!?;:\"'()") for w in text.split()} | set(re.findall(r"\w+", text))
    return bool({word, word + "s", word + "es" * word.endswith(("s", "x", "z", "ch", "sh")), word.removesuffix("s") if len(word) > 3 else word, word.removesuffix("'s")} & found)


def _at_a_time(reminders: list, words: list) -> list:
    """The ones at the time in these words: "7 am", or "gym 7 am" for the gym one. "7" alone can be the morning or the evening."""
    for start in range(len(words)):
        for end in (start + 2, start + 1):
            time_said, others = " ".join(words[start:end]), words[:start] + words[end:]
            clock = _parse_clock_time(time_said)
            if clock and end <= len(words):
                either = not re.search(r"[ap]|noon|midnight", time_said) and 0 < clock.hour < 13
                at = [(r, dt.datetime.fromtimestamp(r["due"])) for r in reminders]
                return [r for r, due in at if due.minute == clock.minute and (due.hour == clock.hour or either and due.hour % 12 == clock.hour % 12)
                        and all(_has_word(r["text"], w) for w in others)]
    return []


def _what_and_when(reminder) -> str:
    """"Take pills, at 7 AM" """
    text = reminder["text"].rstrip(".!")
    return f"{text[:1].upper()}{text[1:]}, at {dt.datetime.fromtimestamp(reminder['due']).strftime('%I:%M %p').lstrip('0').replace(':00', '')},"


def _told_apart(alike: list) -> str:
    """Several with the same words: "your alarm tomorrow at 7:00 AM, and your alarm every day at 8:00 AM"."""
    named = []
    for r in alike:
        due, text = dt.datetime.fromtimestamp(r["due"]), r["text"].rstrip(".!")
        text = "your alarm" if text == "Wake up! It's your alarm" else "a timer that ends" if text == "Your timer is done" else text
        often = r.get("repeat")
        named.append(f"{text} {f'every {due:%A}' if often == 'weekly' else REPEATS[often][1]} at {due.strftime('%I:%M %p').lstrip('0')}" if often in REPEATS else f"{text} {_say_when(due)}")
    return ", and ".join(named).replace(":00", "")


# Turtle's own words for an alarm and a timer. "Test the smoke alarm", "wake up Anna" and "focus on homework" are reminders like any other.
_ALARM = re.compile(r"wake up\b(?! (?!(?:for|at|early|now|and|to|it's|time)\b)\w)|(?:(?:your|my|the) )?(?:(?:morning|evening|night|daily|weekly|weekday|weekend|work|school|early|first|second|new|next) )?alarm\W*$", re.I)
_TIMER = re.compile(r"your (?:.+ )?timer\b.*\bis done\b|(?:\d+ minute )?(?!(?:buy|get|find|bring|fix|set|reset|order|return|sell|clean|test|check|the|a|my)\b)(?:[\w'-]+ )?timer\W*$|focus time is over\b|pomodoro focus\b", re.I)


def _is_alarm(item) -> bool:
    return bool(_ALARM.match(item["text"].strip()))


def _is_timer(item) -> bool:
    return "focus" in item or "pomodoro" in item or bool(_TIMER.match(item["text"].strip()))


def _rings(item) -> bool:
    return _is_alarm(item) or _is_timer(item)
IN_USE = "Another program is using your reminders right now. Please try again in a moment."


class Reminders:
    """A small to-remind list saved as JSON. Thread-safe."""

    def __init__(self, path=config.REMINDERS_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.choices = []                        # the ones read out in "There are 2: ... Tell me which one" (see followup.py)
        self.items = [r for r in store.read_json(path, list) if _is_reminder(r)]
        self.unread = store.locked(path)         # in use when Turtle started: what is in it is not known yet
        self.read_later = []                     # what was read in after the start: not new, only late
        self.next_look = 0.0
        self.unsaved = False                     # the file was in use when something changed: a cancelled alarm must not come back after a restart

    def _catch_up(self):
        """The file was in use when Turtle started (a virus scan, a backup): read it now, or no saved alarm would ring."""
        if self.unread and time.time() >= self.next_look:
            self.next_look = time.time() + 10
            saved = [r for r in store.read_json(self.path, list) if _is_reminder(r)]
            self.unread = store.locked(self.path)
            timer, routines = any("pomodoro" in r or "focus" in r for r in self.items), {r.get("routine") for r in self.items} - {None}
            saved = [r for r in saved if not (timer and ("pomodoro" in r or "focus" in r)) and r.get("routine") not in routines]       # replaced meanwhile
            self.items, self.read_later = sorted(self.items + saved, key=lambda r: r["due"]), self.read_later + saved

    def _save(self) -> bool:
        """False if the disk is full or the file is locked: the reminders still ring as long as Turtle runs."""
        self._catch_up()
        if self.unread:                          # saving now would lose what is in it
            self.unsaved = True
            return False
        store.trust(self.path)
        self.unsaved, self.next_look = not store.try_write_json(self.path, self.items), time.time() + 60
        return not self.unsaved

    def any_due(self) -> bool:
        now = time.time()
        return any(item["due"] <= now for item in self.items)

    def add(self, text: str, minutes: float = None, at: str = None, repeat: str = None, day: str = None) -> str:
        """Add a reminder `minutes` from now, or at a clock time like '15:30' or '3:30 PM'."""
        when, repeat, once = None, str(repeat or "").strip().lower(), ""
        same = {"every day": "daily", "everyday": "daily", "each day": "daily", "every weekday": "weekdays", "weekday": "weekdays", "every weekend": "weekends", "weekend": "weekends", "every week": "weekly"}
        repeat = same.get(repeat, repeat)
        named = str(day or "").strip().lower()                              # an AI may write the repeat here
        if named in REPEATS or named.startswith("every") and named in same:
            repeat, day = same.get(named, named), None
        elif re.fullmatch(rf"(?:every|each) (?:{'|'.join(WEEKDAYS)})", named):
            repeat, day = "weekly", named.split()[1]
        elif len(named) >= 3 and re.fullmatch(r"(?:mon|tues?|wed|thu|thurs?|fri|sat|sun)\.?", named):
            day = next(d for d in WEEKDAYS if d.startswith(named[:3]))
        if len({d for d in WEEKDAYS if d in named}) > 1:
            return "I can set only one day at a time. Say it again for each day."
        weekly = re.fullmatch(rf"(?:(?:every|each|weekly on|on) )?({'|'.join(WEEKDAYS)})s?", repeat)
        if weekly:
            repeat, day = "weekly", weekly[1]
        if repeat not in REPEATS and re.search(r"month|year|hour|minute|other|second|third|fortnight|\b(?:every|each)\b|\d (?:day|week)", repeat):
            once = " But only once: I can repeat something every day, on weekdays, at weekends or once a week."
        if at:
            when = _parse_clock_time(at)
            if when is not None and day and str(day).lower() not in ("today", "tonight"):
                when = _on_day(str(day), when.time())
            if when is not None and repeat in REPEATS:
                when = _next_time(when, repeat)
        if when is None and minutes is not None:
            try:                                 # real minutes, also in a night when the clocks change
                when = dt.datetime.fromtimestamp(dt.datetime.now().timestamp() + float(minutes) * 60)
            except (ValueError, TypeError, OverflowError, OSError):      # "ten", nan, a number too big to be a time
                when = None
        # compared in seconds: when the clocks go back, 3:15 can come after 3:55
        if when is None or not dt.datetime(2000, 1, 1) < when < dt.datetime(2090, 1, 1) \
                or when.timestamp() <= dt.datetime.now().timestamp() - 60:
            return "Sorry, I didn't catch when to remind you."
        with self.lock:
            item = {"text": text, "due": when.timestamp()}
            if minutes is not None and not at and re.search(r"\btimer\b", text):
                item["length"] = float(minutes)          # "the 10 minute timer"
            if repeat in REPEATS:
                item["repeat"], item["clock"] = repeat, f"{when:%H:%M}"
            self.items.append(item)
            self.items.sort(key=lambda r: r["due"])
            but = "" if self._save() else " But I couldn't save it, so it's gone if I restart."
        do = "wake" if text.startswith("Wake up!") else "remind"
        if repeat in REPEATS:
            often = f"every {when:%A}" if repeat == "weekly" else REPEATS[repeat][1]
            return f"Okay, I'll {do} you {often} at {when.strftime('%I:%M %p').lstrip('0')}.{but}"
        return f"Okay, I'll {do} you {_say_when(when)}.{once}{but}"

    def pop_due(self):
        """Remove and return reminders whose time has come."""
        with self.lock:
            if (self.unsaved or self.unread) and time.time() >= self.next_look:
                self._save()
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
                    if item.get("repeat") in REPEATS:            # ring again tomorrow, or next week
                        when = _next_time(_asked_for(item), item["repeat"])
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
            self._catch_up()
            if not self.items:
                return "not known now: another program is using the file" if self.unread else "none"
            soon = time.time() + 6 * 86400
            return "; ".join(
                f"{dt.datetime.fromtimestamp(r['due']).strftime('%a %I:%M %p' if r['due'] < soon else '%a %d %b %I:%M %p')}: {r['text']}"
                + (f" ({REPEATS[r['repeat']][1]})" if r.get("repeat") in REPEATS else "")
                for r in self.items)

    def add_routine(self, name: str, at: str, repeat="daily") -> str:
        """Run a routine ("study mode") every day (or on weekdays, at weekends) at this time. One time per routine."""
        when, repeat = _parse_clock_time(at), repeat if repeat in ("weekdays", "weekends") else "daily"
        if when is None or name not in _routines():
            return "Sorry, I didn't catch which routine and when."
        when = _next_time(when, repeat)
        with self.lock:
            self.items = [r for r in self.items if r.get("routine") != name]
            self.items.append({"text": f"{name} mode", "due": when.timestamp(), "repeat": repeat, "clock": f"{when:%H:%M}", "routine": name})
            self.items.sort(key=lambda r: r["due"])
            self._save()
        return f"Okay, I'll start {name} mode {REPEATS[repeat][1]} at {when.strftime('%I:%M %p').lstrip('0')}."

    def stop_routine(self, name: str) -> str:
        with self.lock:
            self._catch_up()
            if self.unread:
                return IN_USE
            kept = [r for r in self.items if r.get("routine") != name]
            if len(kept) == len(self.items):
                return f"{name.title()} mode isn't timed."
            self.items = kept
            self._save()
        return f"Okay, {name} mode won't start by itself any more."

    def _meant(self, kind: str, what: str):
        """(the reminders meant by these words, this time or this day, a remark), or a string: what to say when that isn't clear."""
        self._catch_up()
        if self.unread:
            return IN_USE
        what = re.sub(r"\bi (?:just |have |already )?(?:set|made|created|added)\b", "", what.lower())                          # "the alarm I set for tomorrow"
        long = _length_in(what) if kind.startswith("timer") else None
        what = long[1] if long else what
        what = re.sub(r"\bearliest\b", "first", re.sub(r"\b(?:last|latest)\b", "", what) if kind.startswith("alarm") else what)
        several = re.fullmatch(rf"(?:(?:the|my|at|all) )*({_AT}(?:(?:,? and |, ?)(?:the |my |at )?{_AT})+)(?: ones?)?", what.strip())
        if several:                                                                     # "alarms 7 and 8 am"
            times = re.findall(_AT, several[1])
            half = re.search(r" ?[ap]m$", times[-1])
            found = [self._meant(kind.rstrip("s"), t + (half[0] if half and t.isdigit() else "")) for t in times]
            self.choices = []                                                           # they may belong to another of these times
            unclear = next((f"{f} So I cancelled nothing." for f in found if isinstance(f, str)), None)
            return unclear or ([r for r in self.items if any(r in f[0] for f in found)], "")
        said = [w for w in (re.sub(rf"^({'|'.join(WEEKDAYS)}|today|tomorrow)'s$", r"\1", w.strip(".,!?;:\"'")) for w in what.lower().split()) if w]
        after_next = {w for before, w in zip(said, said[1:]) if before == "next" and w in WEEKDAYS}                          # "next Friday" is never today
        said = [w for w, after in zip(said, [*said[1:], ""]) if not (w == "next" and after in WEEKDAYS)]
        at = next(([w, after] if re.fullmatch(r"[ap]\.?m", after) else [w] for before, w, after in zip(said, said[1:], [*said[2:], ""])
                   if before == "at" and _parse_clock_time(w)), [])                    # "at 5" is a time, not the 5 of "buy 5 apples"
        if at and any(f"at {at[0]}" in r["text"].lower() for r in self.items):          # "be at 5 Main Street"
            at = []
        every = {w for before, w in zip(said, said[1:]) if before in ("every", "each") and w.rstrip("s") in WEEKDAYS}        # "every Monday"
        days = list(dict.fromkeys(w.rstrip("s") for w in said if w.rstrip("s") in (*WEEKDAYS, "today", "tomorrow")))
        everything = any(w in ("all", "every", "each") and not (w != "all" and after.rstrip("s") in WEEKDAYS) for w, after in zip(said, [*said[1:], ""]))
        words = [w for w in said if w.rstrip("s") not in days and w not in (
            "all", "every", "each", "of", "my", "the", "a", "an", "to", "for", "at", "that", "this", "about", "on", "and", "o'clock", "oclock")]
        if not words and not days and (any(w in ("about", "on", "for", "at", "to") for w in said) or said[-1:] == ["of"]):   # the end was not heard
            return "Which one do you mean?"
        matches = [r for r in self.items if not r.get("routine")]                       # timed routines have their own "stop"
        if kind.startswith("alarm"):
            matches = [r for r in matches if _is_alarm(r)] or [r for r in matches if words and re.search("alarm|wake", r["text"], re.I) and all(_has_word(r["text"], w) for w in words)]     # "my smoke alarm"
        elif kind.startswith("timer"):
            matches = [r for r in matches if _is_timer(r) and (not long or _so_long(r, long[0]))]
        for word, repeat in (("daily", "daily"), ("weekly", "weekly"), ("weekday", "weekdays"), ("weekdays", "weekdays"), ("weekends", "weekends"), ("weekend", "weekends")):
            if word in words and not any(_has_word(r["text"], word) for r in matches):  # "my daily alarm"
                words.remove(word)
                matches = [r for r in matches if r.get("repeat") == repeat]
        remark, soonest = "", False
        for word, hours in (("morning", range(4, 12)), ("afternoon", range(12, 18)), ("evening", range(17, 24)), ("night", (20, 21, 22, 23, 0, 1, 2, 3, 4))):
            if word in words and not any(_has_word(r["text"], word) for r in matches):  # "my morning alarm"
                words.remove(word)
                matches = [r for r in matches if dt.datetime.fromtimestamp(r["due"]).hour in hours]
        if re.match(r"\s*(?:(?:the|my|of|all) )*both\b", what) or kind.endswith("s") and re.match(r"\s*(?:(?:the|my|all|these|those|next|first) )*two\b(?! ?(?:o'?clock|[ap]\.? ?m\b))", what):
            if "next" in said or "first" in said:
                return "Which two do you mean? Tell me their times, for example: seven and eight."
            words = [w for w in words if w not in ("both", "two")]
            if kind.startswith("reminder"):                                             # an alarm is not one of "both reminders"
                matches = [r for r in matches if not _rings(r)]
            if len(matches) != 2:
                return f"I found {len(matches)}, not two, so I cancelled nothing."
            kind, everything = kind.rstrip("s"), True
        for word in ("next", "first", "says", "saying"):
            if word in words and not any(_has_word(r["text"], word) for r in matches):  # "my next alarm", "the one that says call Mom"
                words.remove(word)
                soonest = soonest or word in ("next", "first")
        if at:
            words = [w for i, w in enumerate(words) if w not in at]
            matches = _at_a_time(matches, at)
        if words:
            matches = [r for r in matches if all(_has_word(r["text"], w) for w in words)] or _at_a_time(matches, words)
        if soonest and not days and kind.startswith("reminder"):                                   # "my next reminder" is not the alarm before it
            matches = [r for r in matches if not _rings(r)] or matches
        if soonest and matches and not days:
            matches = [min(matches, key=lambda r: r["due"])]
            remark = f" That was the one {_say_when(dt.datetime.fromtimestamp(matches[0]['due']))}."
        if days:
            picked, none, most = [], [], 0
            for name in days:
                found = self._on_that_day(matches, name, name in {w.rstrip("s") for w in every}, name in after_next)
                if isinstance(found, str):
                    return found
                on_day, still = found
                picked += [r for r in on_day if r not in picked]
                most = max(most, len(on_day))
                none += [name.title() if name in WEEKDAYS else name] * (not on_day)
                if still and on_day:
                    remark = f" {_what_and_when(still[0])} still comes, because it repeats."
            if picked and none:
                remark += f" I found none for {' and '.join(none)}."
            matches, everything = picked, everything or len(days) > 1 and most == 1        # one for each day
        if matches and kind.startswith("reminder"):                                      # "my reminder for tomorrow" is not the alarm, and "all my reminders" are not the alarms
            real = [r for r in matches if not _rings(r)]
            if (days or at) and not words and not real:
                return f"I found no reminder then, only an alarm or timer: {_what_and_when(matches[0]).rstrip(',')}. Say alarm or timer if you mean that one."
            if not real and not any(_has_word(r["text"], w) for r in matches for w in words):
                return ("I found no reminder like that, only an alarm or timer, and I left it alone." if any(not _rings(r) and not r.get("routine") for r in self.items)
                        else "You have no reminders, only alarms or timers, and I left them alone.")
            matches = real or matches
        if not matches:
            return "I couldn't find that one."
        if len(matches) > 1 and not (everything or kind.endswith("s")):
            self.choices = [dict(r) for r in matches]
            alike = len({r["text"] for r in matches[:4]}) < len(matches[:4])            # two alarms: only their times differ
            names = _told_apart(matches[:4]) if alike else ", ".join(r["text"] for r in matches[:4])
            return f"There are {len(matches)}: {names}. Tell me which one, or say cancel all {kind.rstrip('s')}s."
        return matches, remark

    @staticmethod
    def _on_that_day(matches, name: str, every: bool, not_today=False):
        """Of these reminders (the ones for "Friday", the ones that come that day too but also on others), or what to ask."""
        today = dt.date.today()
        ahead = {"today": 0, "tomorrow": 1}.get(name)
        if ahead is None:
            ahead = (WEEKDAYS.index(name) - today.weekday()) % 7 or (0 if not not_today and any(dt.date.fromtimestamp(r["due"]) == today for r in matches) else 7)
        day = today + dt.timedelta(days=ahead)
        weekly = [r for r in matches if r.get("repeat") == "weekly" and dt.date.fromtimestamp(r["due"]).weekday() == day.weekday()]
        if every:
            return weekly, []
        by_text = [r for r in matches if _has_word(r["text"], name)]                    # "submit the Friday report"
        by_day = [r for r in matches if r not in by_text and dt.date.fromtimestamp(r["due"]) == day and not r.get("repeat")]
        again = [r for r in matches if r not in by_text and r.get("repeat") in ("daily", "weekdays" if day.weekday() < 5 else "weekends")]
        if name in WEEKDAYS:
            by_day += [r for r in weekly if r not in by_text]                           # "my Monday reminder": the one for every Monday
        else:
            again += [r for r in weekly if r not in by_text]
        if by_text and (len(matches) > len(by_text)) and (by_day or again):
            both = by_text + by_day + again
            return f"There are {len(both)}: {', '.join(r['text'] for r in both[:4])}. Tell me which one, by its words."
        if again and not by_text and not by_day:
            if len(again) > 1:
                return f"{' and '.join(_what_and_when(r) for r in again[:3])} repeat, so I didn't change them for one day."
            return f"{_what_and_when(again[0])} repeats, so I didn't change it for one day. To stop it for good, name its time without the day."
        return by_text or by_day, again

    def _this_one(self, only):
        self._catch_up()
        return ([r for r in self.items if r == only][:1], "") if only in self.items else "That one isn't there any more."

    def _all_but(self, kind: str, what: str):
        """"All except the 7 am one", "my 7 am but keep the 8 am one": like _meant, or None when it says nothing of the kind."""
        m = re.fullmatch(r"(?P<these>.*?) ?\b(?:except(?: for)?|apart from|but not|but keep|but)\b (?P<keep>.+)", what.lower().strip(" .!"))
        if not m:
            return None
        if "everything" in m["these"]:
            return "Do you mean only your alarms, or your reminders too? Say, for example: cancel all alarms except the 7 am one."
        found = self._meant(kind, m["these"] or "all")
        if isinstance(found, str) or not kind.endswith("s") and not re.search(r"\b(?:all|every|each)\b", m["these"]):
            return "I can't leave out one day or one time of it, so I cancelled nothing." if re.search(r"\b(?:except|apart from)\b", what.lower()) else found
        named = re.search(r"\b((?:alarm|timer|reminder)s?)$", m["keep"])                     # "all reminders except my alarm"
        keep = self._meant(named[1] if named else kind.rstrip("s"), re.sub(r" ?\b(?:ones?|alarms?|timers?|reminders?)$", "", m["keep"]))
        if isinstance(keep, str):
            return "I couldn't find the one you want to keep, so I cancelled nothing."
        rest = [r for r in found[0] if r not in keep[0]]
        return (rest, f" I kept {_what_and_when(keep[0][0]).rstrip(',')}.") if rest else "There is nothing else to cancel."

    def cancel(self, kind: str = "reminder", what: str = "", only: dict = None) -> str:
        """Cancel one reminder (by its words, time or day), or all of them. only: exactly this one."""
        with self.lock:
            found = self._this_one(only) if only else self._meant(kind, what)
            if found == "I couldn't find that one.":
                found = self._all_but(kind, what) or found
            if isinstance(found, str):
                return found
            matches, remark = found
            self.items = [r for r in self.items if r not in matches] if not only else [r for r in self.items if r is not matches[0]]
            self._save()
        if len(matches) > 1:
            ringing = sum(_rings(r) for r in matches) if kind.startswith("reminder") else 0
            return f"Cancelled {len(matches)}{f', {ringing} of them alarms or timers' if ringing else ''}.{remark}"
        plain = not _rings(matches[0])        # its name shows if it was the right one
        return (f"Cancelled: {matches[0]['text'].rstrip('.!')}." if plain else "Cancelled.") + remark

    def name_it(self, only: dict, text: str) -> str:
        """What a reminder without words is about, said afterwards."""
        with self.lock:
            if only not in self.items:
                return "That one isn't there any more."
            self.items = [{**r, "text": text} if r == only else r for r in self.items]
            self._save()
        return f"Okay, I'll remind you {_say_when(dt.datetime.fromtimestamp(only['due']))}: {text}."

    def move(self, kind: str, what: str = "", at: str = "", day: str = None, minutes: float = 0, only: dict = None, length: float = None) -> str:
        """The same alarm or reminder at another time ("move my alarm to 8"), or some minutes later or earlier."""
        with self.lock:
            found = self._this_one(only) if only else self._meant(kind.rstrip("s"), what)
            if isinstance(found, str):
                return re.sub(r", or say cancel all \w+", "", found)
            matches = found[0]
            if len(matches) > 1:
                return "Which one do you mean? I move one at a time."
            old, often = dt.datetime.fromtimestamp(matches[0]["due"]), matches[0].get("repeat")
            repeats = {"every day": "daily", "everyday": "daily", "each day": "daily", "daily": "daily", "every weekday": "weekdays", "weekdays": "weekdays", "every weekend": "weekends",
                       "weekends": "weekends"}.get(re.sub(r"^on ", "", (day or "").strip().lower()))
            if repeats:                                                          # "make my alarm daily"
                often, day = repeats, None
                at = at or f"{old:%I:%M %p}"
            if often in REPEATS and often != "weekly" and day:
                return f"That one comes {REPEATS[often][1]}, so I can't move it for one day. Say the new time without a day to change it for good."
            if minutes:
                when = dt.datetime.fromtimestamp(matches[0]["due"] + minutes * 60)
            else:
                bare = re.fullmatch(r"(?:[1-9]|1[0-2])(?::\d\d)?", at)            # "8": in the morning if the old one was
                times = [_parse_clock_time(t) for t in ((at + " pm", at + " am") if bare else (at,))] if at or not day else [old]
                if None in times:
                    return "Sorry, I didn't catch the new time."
                when = min((dt.datetime.combine(old.date(), t.time()) for t in times), key=lambda w: abs(w - old))
                when = _on_day(day, when.time()) if day else when
            if when is None or minutes and when.timestamp() <= dt.datetime.now().timestamp():
                return "Sorry, I didn't catch the new time."
            if often in REPEATS:
                when = _next_time(when, often)                                   # a weekly one stays on its day
            while not minutes and when <= dt.datetime.now():
                when += dt.timedelta(days=1)
            if "length" in matches[0]:           # a longer or shorter timer now
                matches[0]["length"] = length or matches[0]["length"] + (when.timestamp() - matches[0]["due"]) / 60
            matches[0]["due"] = when.timestamp()
            if repeats:
                matches[0]["repeat"] = repeats
            if matches[0].get("repeat"):
                matches[0]["clock"] = f"{when:%H:%M}"
            self.items.sort(key=lambda r: r["due"])
            self._save()
        return f"Okay, it's now {_say_when(when)}{', ' + REPEATS[often][1] if often in REPEATS else ''}."

    def mark_snoozed(self, text="Wake up! It's your alarm"):
        """The newest "snooze" alarm, so "turn off the alarm" knows it belongs to the one that rang."""
        with self.lock:
            fresh = [r for r in self.items if r["text"] == text and not r.get("repeat")]
            if fresh:
                min(fresh, key=lambda r: r["due"])["snoozed"] = True
                self._save()

    def quiet(self) -> str:
        """"Turn off the alarm" just after it rang: its snooze goes too, other alarms stay (and are named)."""
        with self.lock:
            self._catch_up()
            self.items = [r for r in self.items if not r.get("snoozed")]
            self._save()
            later = [r["due"] for r in self.items if _is_alarm(r)]
        if not later:
            return "Okay, the alarm is off."
        clock = dt.datetime.fromtimestamp(min(later)).strftime("%I:%M %p").lstrip("0")
        return f"Okay, the alarm is off. Your next alarm is still set for {clock}."

    def time_left(self, what="") -> str:
        """How long until the next timer (or, without one, the next reminder). what: the one with these words ("pizza")."""
        with self.lock:
            self._catch_up()
            timers = [r for r in self.items if _is_timer(r)]
            long = _length_in(what)
            if long:
                timers = [r for r in timers if _so_long(r, long[0])]
                if not timers:
                    return IN_USE if self.unread else f"You have no {what} timer."
            elif what:
                timers = [r for r in self.items if all(_has_word(r["text"], w) for w in what.lower().split())]
                if not timers:
                    return IN_USE if self.unread else f"You have no {what} timer."
            item = (timers or self.items or [None])[0]
        if not item:
            return IN_USE if self.unread else "Nothing is running."
        minutes = max(0.0, (item["due"] - time.time()) / 60)
        if minutes > 60:
            hours, rest = divmod(round(minutes), 60)
            left = _say_duration(hours * 60) + (f" and {_say_duration(rest)}" if rest else "")
        else:
            left = _say_duration(minutes if minutes < 5 else round(minutes))          # nobody wants to hear "25 minutes and 13 seconds"
        if "pomodoro" in item:
            state = item["pomodoro"]
            what = "focus" if state["phase"] == "focus" else "break"
            return f"{left} left of {what}, round {state['round']} of {ROUNDS}."
        name = "your focus time" if "focus" in item["text"].lower() else "your timer" if timers else item["text"]
        return f"{left} left until {name}." if not timers else f"{left} left on {name}."

    def clear(self) -> str:
        with self.lock:
            self._catch_up()
            if self.unread:
                return IN_USE
            self.items = [r for r in self.items if r.get("routine")]
            self._save()
        return "All reminders cleared."


def _parse_clock_time(text: str):
    """'15:30', '3:30 pm', '3 pm' -> the next datetime at that time."""
    text = {"noon": "12 pm", "midnight": "12 am"}.get(text.strip().lower(), text)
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


def memory_reply(t: str, text=""):
    """'My name is Sam', 'remember that...', 'what's my name?', 'forget everything about me'."""
    import memory
    called = re.search(r"\bcall me ([a-z][a-z'-]{1,20})\b", t)
    if called and (called.group(1) in NOT_NAMES or re.search(r"\b(remind|wake)\b", t)):
        called = None                        # "can you call me later" is not a name
    m = (called
         or re.search(r"^(?:my name is|my name's|i am called|i'm called) ([a-z][a-z'-]{1,20})(?: [a-z'-]{1,20})?$", t))
    if m and m.group(1) not in NOT_NAMES and m.group(1) != "nothing" and not re.search(r"\b(don't|do not|never|stop) call me\b", t):
        name = memory.set_name(m.group(1))
        hook = UI_HOOKS.get("name")
        if hook:
            hook(name)
        return f"Nice to meet you, {name}. I'll remember that.", []
    if re.fullmatch(r"what('s| is) my name|do you (know|remember) my name|who am i", t):
        name = memory.name()
        return (f"Your name is {name}." if name else "I don't know your name yet. Tell me: my name is..."), []
    m = re.fullmatch(r"(?:please )?(?:remember (?:that )?|(?:don't|do not|never) forget that )(.{3,200})", t)
    if m and re.fullmatch(r"(?:this|that|it|them|these|those|please|one|too|forever|for (?:me|later)|everything|all(?: of)? (?:this|that|it)|what (?:i|you) (?:just )?(?:said|told you|say))(?: one| too| for me| please| forever| for later)*", m.group(1).strip()):
        return None                          # "remember this": the AI knows what was said before
    if m and not re.match(r"(?:to|me to|when|how|if|whether|the time|that time) ", m.group(1)):        # "remind me to..." style goes to reminders
        swap = {"i": "you", "i'm": "you're", "am": "are", "my": "your", "me": "you", "mine": "yours", "myself": "yourself"}
        said, at = " ".join(text.split()), " ".join(text.split()).lower().find(m.group(1))
        own = said[at:at + len(m.group(1))] if at >= 0 else m.group(1)                       # your capitals: "IT", "Anna"
        fact = " ".join(swap.get(word.lower(), word) for word in own.split())
        if not memory.add_fact(fact[:1].upper() + fact[1:]) and memory.full():                  # "I study IT" -> "You study IT"
            return memory.FULL, []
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
    return None


_POLITELY = re.compile(r"^(?:please |just |(?:can|could|would|will) you |i(?: want|'d like) you to |you (?:can|should) )+|(?: please| now| right now| for me)+$")
_LAST_TALK = re.compile(r"forget (?:that|this|what i(?: just)? said|the last thing(?: i said)?)|don't remember (?:that|this)")
_ALL_OF_IT = re.compile(r"forget (?:about )?(?:everything|all)(?: (?:that )?you (?:know|remember|have|saved|learned|learnt))?(?: (?:about|on) me)?|"
                        r"(?:delete|erase|clear|wipe|reset|empty) (?:all (?:of )?)?(?:my|your|the) (?:whole |entire )?(?:memory|memories)(?: (?:of|about) me)?|"
                        r"(?:delete|erase|remove|wipe) everything (?:(?:that )?you (?:know|remember|have|saved)(?: (?:about|on) me)?|about me)")
_OLD_TALKS = re.compile(r"(?:forget|delete|erase|clear|wipe|remove) (?:all (?:of )?)?(?:our|my|the|your) (?:(?:old|past|previous|whole|entire) )*"
                        r"(?:conversations?|talks|chats?|(?:chat|conversation|talk) history|diary)")
_ONE_FACT = re.compile(r"forget (?:about )?(?:the fact )?((?:that|where|what|when|who|how|which) .*\b(?:i|i'm|i've|my|me)\b.*|my .+)")
_UNCLEAR = re.compile(r"forget (?:about )?me|forget (?:everything|all) (?:that |of )?(?:i|we)\b.*|(?:delete|erase|remove|clear) (?:all )?(?:of )?my (?:personal )?(?:data|information|info|details)")
_NOT_A_FACT = re.compile(r"\b(?:alarms?|timers?|reminders?|meetings?|events?|appointments?|lists?|notes?|tasks?|songs?|music|calls?|messages?)\b")


_reading = threading.local()           # .only: a sentence is being read to find out what it means, so nothing may be forgotten yet


def forget_reply(t: str, remote=False):
    """"Forget that", "forget my name", "forget where I live", "forget everything about me". The AI can't delete anything, so it must not answer these."""
    import memory
    t = _POLITELY.sub("", _POLITELY.sub("", t))
    fact = _ONE_FACT.fullmatch(t)
    if fact and (len(t.split()) > 12 or _NOT_A_FACT.search(t)):
        fact = None
    if not (fact or any(words.fullmatch(t) for words in (_LAST_TALK, _ALL_OF_IT, _OLD_TALKS, _UNCLEAR))):
        return None
    if remote:
        return "I only forget things when you ask me at the laptop.", []
    if getattr(_reading, "only", False):
        return "", [{"type": "forgot", "words": t}]
    done, hook = [{"type": "forgot"}], UI_HOOKS.get("name")
    if _LAST_TALK.fullmatch(t):
        return ("Okay, I've forgotten that." if memory.forget_last() else "There's nothing to forget."), done
    if _ALL_OF_IT.fullmatch(t):
        if not memory.forget_all():
            if store.held():
                return "Another program is using my memory right now, so I couldn't forget everything. Please say it again in a moment.", done
            return "I forgot the facts, but I couldn't delete our old talks. Please try again in a moment.", done
        if hook:
            hook("")
        return f"Okay, I've forgotten what I knew about you, and our talks. {memory.STAYS}", done
    if _OLD_TALKS.fullmatch(t):
        if not memory.forget_talks():
            return "I couldn't delete our old talks. Please try again in a moment.", done
        left = len(memory.load()["facts"])
        return "Okay, I've deleted our old talks." + (f" I still know {left} fact{'s' * (left != 1)} about you." if left else ""), done
    if t == "forget my name":
        memory.forget_name()
        if hook:
            hook("")
        return "Okay, I've forgotten your name.", done
    gone = memory.forget_facts(fact[1]) if fact else []
    if gone:
        return f"Okay, I've forgotten this: {'. '.join(gone[:3])}." + (f" And {len(gone) - 3} more." if len(gone) > 3 else ""), done
    return (("I found no saved fact with those words. Ask me what I remember about you" if fact else "Nothing is deleted yet. For only the last thing, say: forget that")
            + ". For all facts and old talks, say: forget everything about me."), []


# Short commands and what speech recognition made of them (in noise, or with an accent). Whole sentences only, so ordinary talk stays as it is.
_ENDS = r"(?=[\s.!?]*$)"
_MISHEARD = [(re.compile(wrong, re.I), right) for wrong, right in (
    (rf"^((?:(?:set|switch|go|put|change)(?: it)? (?:to|on|into) |turn on )?)(?:triple|turtle|terrible) mode{_ENDS}", r"\1turbo mode"),
    (rf"^((?:(?:set|switch|go|put|change)(?: it)? (?:to|on|into) |turn on )?)silence mode{_ENDS}", r"\1silent mode"),
    (rf"^((?:(?:set|switch|go|put|change)(?: it)? (?:to|on|into) |turn on )?)(?:bounce|bounced|balance) mode{_ENDS}", r"\1balanced mode"),
    (r"\blap top\b", "laptop"),
    (rf"^(?:luck|lack|look|log) (my|the) (laptop|computer|pc){_ENDS}", r"lock \1 \2"),
    (r"^(?:said|sad) (?=(?:an? |the |my )?(?:alarm|timer|reminder)\b)", "set "),
    (r"^(?:reminds|remained|remains) me (?=(?:to|at|in|on|tomorrow)\b)", "remind me "),
    (r"^((?:set|make|put) (?:an?|the|my) (?:alarm|timer)) four (?=\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b)", r"\1 for "),
    (r"^((?:set|turn|put|change|make) (?:the |my )?(?:volume|brightness)) 2 (?=\d)", r"\1 to "),
    (r"(?<=\d) per cent\b", " percent"),
    (r"\b(my|the) (?:2|to)-do[- ]list\b", r"\1 to-do list"),
    (r"^open up (?=\w)", "open "),
    (r"^play: ", "play "),
    ('^((?:play|open|close|add) )["\u201c]([^"\u201c\u201d]+)["\u201d]', r"\1\2"),
    (rf"^(?:f?rightness|lightness) (maximum|minimum|up|down|\d+(?: percent|%)?){_ENDS}", r"brightness \1"),
    (rf"^(?:it was|who's|quit|quits) me on (?!discord|whatsapp|telegram|instagram|tiktok|spotify|youtube|teams|zoom|the\b|my\b|your\b|that\b|a\b)([\w ]+?){_ENDS}", r"quiz me on \1"),
    (r"\bkeyword,? (?=lights?\b)", "keyboard "),
    (rf"^(?:keyboard|keyword),? (?:lite|like|lights?),? (?:media|median){_ENDS}", "keyboard light medium"),
    (rf"^keyboard (?:lite|like) (?=(?:maximum|minimum|medium|high|low|off|on|\d+){_ENDS})", "keyboard light "),
    (rf"^(?:sub)?scribe my screen{_ENDS}", "describe my screen"),
    (r"^(?:week|walk) me up (?=(?:at|in|tomorrow)\b)", "wake me up "),
    (rf"^how long (?:he's|has(?: it)?|is it|it's) left on my (?:timer|timing){_ENDS}", "how long is left on my timer"))]
# "at 6.30": a time, when the sentence is about one
_ABOUT_TIME = re.compile(r"\b(?:remind|wake|alarms?|snooze|calendar|meeting|appointment)\b", re.I)
_DOT_TIME = re.compile(r"\b(at|until|till|before|by|around|(?<=alarm )(?:for|to)|(?<=up )for) ((?:[01]?\d|2[0-3]))\.([0-5]\d)(?![\d%]|\.\d| ?(?:percent|euros?|dollars?|kilos?|km|kilometers?|miles?|hours?|minutes?)\b)", re.I)


def fix_misheard(text: str) -> str:
    """Speech recognition often writes "Notion" as "motion". Put it back, but only where an app or
    widget is meant, so "the laws of motion" stays as it is."""
    text = re.sub(r"\b(voice (?:message|note) to (?:my|the) )(?:television|delegate|telegraph|telegramme)\b", r"\1telegram", text, flags=re.IGNORECASE)
    if _ABOUT_TIME.search(text):
        text = _DOT_TIME.sub(r"\1 \2:\3", text)
        # "seven-thirty", "7-30", "7, 30", "730" and "half-past five"
        text = re.sub(r"\bhalf-past\b", "half past", text, flags=re.I)
        text = re.sub(rf"\b((?:at|for|until) (?:{'|'.join(HOURS)}))-(?=(?:five|ten|fifteen|twenty|thirty|forty|fifty)\b)", r"\1 ", text, flags=re.I)
        text = re.sub(r"\b(alarm (?:for|at|to)|wake me up at) (0?\d|1\d|2[0-3])(?:-|, |(?=[0-5]\d\b))([0-5]\d)(?=(?: ?[ap]\.? ?m\b\.?)?(?: tomorrow| today| please)?[\s.!?]*$)", r"\1 \2:\3", text, flags=re.I)
    for wrong, right in _MISHEARD:
        text = wrong.sub(right, text)
    text = re.sub(r"^((?:please )?(?:(?:switch|set|go|put|turn on|change)(?: (?:it|my laptop|the laptop))?(?: (?:to|on|in|into))?(?: the)? )?(?:windows|silent|turbo|performance|balanced|game|sleep|focus)) mod(?=[\s.!?]*$)", r"\1 mode", text, flags=re.IGNORECASE)
    text = re.sub(r"^((?:start|stop|cancel|pause)(?: the| a)?),? (?:pomodora|polo[- ]?dota|pomodoros?|promo ?doro|pomodor)(?=[\s.!?]*$)", r"\1 pomodoro", text, flags=re.IGNORECASE)
    text = re.sub(r"^to let (?=(?:my|all my|the|that|this) (?:\w+ )?(?:notes?|reminders?|tasks?|alarms?)\b)", "delete ", text, flags=re.IGNORECASE)
    text = re.sub(r"\byou tube\b", "YouTube", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(can|could|should|must|will|would) to-do(?=[\s.!?]*$)", r"\1 do", text, flags=re.IGNORECASE)      # Turtle's own word list makes it hear "to-do"
    # typed on a phone (or misheard): the words for the two settings people ask for most
    text = re.sub(r"\b(?:valume|volum|volyume|vollume|volumn|volumme)\b", "volume", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(?:brightnes|britness|brightnas|brigtness|brightnees|birghtness|brighness|brightnessss?)\b", "brightness", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(open|launch|start|close|show( me)?|go to)( the| my| a)? motion\b", r"\1\3 notion", text,
                  flags=re.IGNORECASE)
    text = re.sub(r"\bmotion(?= (app|widget|page|shortcuts?)\b)", "notion", text, flags=re.IGNORECASE)
    # "notes" comes out as "nodes": only at the end of a notes command, so networking "nodes" stay.
    return re.sub(r"^((?:read|show( me)?|delete|remove|clear|add to)( all)?(?: my| the| that| this)( last)?) node(s?)(?=[\s.!?]*$)",
                  r"\1 note\5", text, flags=re.IGNORECASE)


_STEP = re.compile(r"\b(?:up|down|next|previous|back|skip|louder|quieter|softer|brighter|darker|dimmer|more|less|no|yes)\b", re.I)


_FOR_OTHERS = re.compile(r"\b(?:text|tell (?!me\b)|message|write|type|dictate|say|remember|remind|note|add|send (?!me\b|it\b|the\b))", re.I)
# the full stop of "5 min." and "6 Feb.", but not the one that ends the sentence
_SHORT_DOT = r"(?:\.(?!\s+(?:(?-i:[A-Z])|(?:open|play|set|add|remind|take|send|text|turn|make|show|start|stop|wake|call|delete|cancel|what|how|note|put|close|mute|lock|type|search|tell|say)\b)))?"
_TO_SOMEBODY = re.compile(r"\b(?:text|tell|message|write|call|ask|pay|give|send|owe|owes|meet|with|to|from|email|mail|phone|invite|thank|visit|help|see) $", re.I)


def without_sounds(text: str) -> str:
    """"Um, so, take a screenshot, Turtle." -> "take a screenshot": the name and the little words around a wish. And what people type on a phone."""
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"^\s*[\"\u201c\u201d]([^\"\u201c\u201d]+)[\"\u201c\u201d]\s*$", r"\1", text)
    text = re.sub(r"\b(?:pls|plz)\b", "please", text, flags=re.I)
    text = re.sub(r"\b(?:tmrw|tmr|tom+or+ow)\b", "tomorrow", text, flags=re.I)
    text = re.sub(rf"\b(\d+|{'|'.join(HOURS)}) ?(min|hr|sec)s?\b{_SHORT_DOT}(?!\w)",
                  lambda m: f"{m[1]} {dict(min='minute', hr='hour', sec='second')[m[2].lower()]}{'' if m[1].lower() in ('1', 'one') else 's'}", text, flags=re.I)
    text = re.sub(r"^(\W*(?:please )?)(what|who|how|where|when)s\b", r"\1\2's", text, flags=re.I)
    text = re.sub(r"^(\W*(?:please )?)dont\b", r"\1don't", text, flags=re.I)
    text = re.sub(r"\b(can|could|would|will|do|did|are) u\b", r"\1 you", text, flags=re.I)
    text = re.sub(r"^((?:please )?)(?:remid|remnid|remaind|rmind|remimd) me\b", r"\1remind me", text, flags=re.I)
    text = re.sub(rf"^\W*(?:(?:(?:u+m+|u+h+|e+r+m*|h+m+),?|(?:so|okay|ok|alright|all right|well|hey|{CALLED}),|hey {CALLED},?)\s+)+(?=\w)", "", text, flags=re.I)
    own = _FOR_OTHERS.search(text)
    if not own or re.search(r"^\W*(?:please )?(?:add|put|send (?:my|the|a|an|me|it|this)) (?:(?!\bsay).)*\b(?:to|on|in|via|by) (?:my |the )?(?:[\w-]+ )?(?:list|calendar|telegram|phone)\W*(?:thanks|thank you|thx|[\u2600-\u27bf\U0001F300-\U0001FAFF])\W*$", text, re.I):       # a smiley or "thanks" at the end says nothing, except in a message or a note
        text = re.sub(r"(?<=[\w%.!?])\s*[\u2600-\u27bf\ufe0f\U0001F300-\U0001FAFF]+\s*$", "", text)
        text = text if re.match(r"\W*(?:please )?play\b", text, re.I) else re.sub(r"(?<=[\w%.!?])(?<!\bno)(?<!\bok)(?<!\bokay)(?<!\byes)(?<!\bsay)(?<!\bbut),? (?:many )?(?:thanks|thank you|thx)[ .!]*$", "", text, flags=re.I)
    text = re.sub(r"^\W*please,? (?=\w+ )", "", text, flags=re.I)
    if own and text.rstrip(" .!?").endswith("turtle"):         # "a note: fox, owl, turtle"
        return text
    return re.sub(rf"(?<=[\w%)'\"])[.!?]?,\s*(?:hey )?{CALLED}\W*$", "", text, flags=re.I)


_ORDINALS = {word: number for number, word in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth "
    "twenty-first twenty-second twenty-third twenty-fourth twenty-fifth twenty-sixth twenty-seventh twenty-eighth twenty-ninth thirtieth thirty-first".split(), 1)}
_SHORT_MONTHS = {name[:3]: name for name in "january february march april june july august september october november december".split()} | {"sept": "september"}


def dates_in_digits(text: str) -> str:
    """"on May ninth", "the ninth of May" -> "May 9", "9 May"; "6 Feb" -> "6 February". The words "may" and "march" alone mean no month."""
    short = rf"({'|'.join(sorted(_SHORT_MONTHS, key=len, reverse=True))})\b"
    full = lambda m: _SHORT_MONTHS[m.lower()] if m.islower() else _SHORT_MONTHS[m.lower()].title()  # noqa: E731
    name = lambda m: _TO_SOMEBODY.search(m.string[:m.start()])  # noqa: E731          "pay Jan 20 euros", "call April first"
    text = re.sub(rf"\b(\d{{1,2}}(?:st|nd|rd|th)?(?: of)?) {short}{_SHORT_DOT}", lambda m: f"{m[1]} {full(m[2])}", text, flags=re.I)
    text = re.sub(rf"\b{short}\.? (?=\d{{1,2}}(?:st|nd|rd|th)?\b(?!:))", lambda m: m[0] if name(m) else f"{full(m[1])} ", text, flags=re.I)
    ordinal = "(" + "|".join(word.replace("-", "[- ]") for word in sorted(_ORDINALS, key=len, reverse=True)) + ")"
    number = lambda word: _ORDINALS[word.lower().replace(" ", "-")]  # noqa: E731
    months = "January|February|April|June|July|August|September|October|November|December"
    text = re.sub(rf"\b(?:the )?{ordinal} of ({months}|May|March)\b", lambda m: f"{number(m[1])} {m[2]}", text, flags=re.I)
    return re.sub(rf"\b({months}|(?<=\bon )(?:May|March)) (?:the )?{ordinal}\b", lambda m: m[0] if name(m) else f"{m[1]} {number(m[2])}", text, flags=re.I)


def said_once(text: str) -> str:
    """"To-do list, to-do list, to-do list." is one wish. "Volume up, volume up" is two."""
    parts = [p.strip().lower() for p in re.split(r"[.,!?]+", text) if p.strip()]
    if len(parts) > 1 and len(set(parts)) == 1 and len(parts[0].split()) > 1 and not _STEP.search(parts[0]):
        return re.split(r"[.,!?]+", text.strip(" .,!?"))[0].strip()
    return text


CALLED = "turtle" if config.NAME.lower() == "turtle" else f"(?:turtle|{re.escape(config.NAME.lower())})"       # it always answers to Turtle too


# ------------------------------------------------------------------ is it an order at all?
_POLITE = (r"(?:(?:please|hey|okay|ok|now|just|and|so|but|then|well|yes|yeah|no|also|maybe|i said|(?:can|could|would|will) you|you can|let's|"
           r"go ahead and|i(?:'d| would)? (?:want|like|need) (?:you )?to) )*")
_CONTROL = (r"(?:stop(?! (?:it )?(?:please )?(?:don't|do not|i)\b)|play|put|remind|add|open|set|wake|show|turn|make|change|switch|start|close|"
            r"launch|delete|remove|cancel|clear|lock|mute|unmute|pause|resume|skip|take|dim|raise|lower|increase|decrease|snooze)\b")
_VERB = (rf"(?:{_CONTROL}|(?:note|write|send|text|message|type|search|google|look|find|tell|translate|say|call|read|watch|create|check|"
         r"explain|let|go|give|bring|ring|record|keep|use|move|hide|quit|leave)\b)")
_ORDER = re.compile(_POLITE + _VERB)
_QUESTION = re.compile(r"(?:(?:and|so|but) )?(?:what|how|why|when|where|who|which|is|are|do|does|did|can|could|will|would)(?:'s|'re)?\b")
_NO_ORDER = re.compile(r"\b(?:\w+n't|dont|not|never|cannot|said|says|told|tells|asked|asks|wants|wanted)\b|\bif (?:i|you|we)\b|"
                       r"^(?:(?:but|and|so|hey|no|wait|well) )*(?:why|did|have|has|was|were|should|who|what (?:if|happens|would))\b")
_TAKEN_BACK = re.compile(r"(?:(?:no|wait|oh|sorry|please) )*(?:don't|do not|never ?mind|forget it|not now|cancel that)(?: do (?:it|that))?(?: please)?")
_AN_ORDER_ANYWAY = re.compile(r"(?:please )?(?:don't|do not) (?:let me forget|forget to remind me)\b|never ?mind\b|.*\bnot talking to you\b")


def the_order(t: str, text: str):
    """
    The part of `text` that is an order (t: the same in tidy words), or None: then the brain decides.
      "don't play music", "why did you play music", "Anna said play music"   None
      "play don't stop me now"                                               all of it
      "I can't see, make it brighter"                                        "make it brighter"
    """
    clauses = [c.strip() for c in re.split(r"[,;:.!?]+(?:\s+|$)", text) if c.strip()]
    if len(clauses) > 1 and _TAKEN_BACK.fullmatch(clauses[-1].lower()):
        return None                               # "Play music. No, don't."
    if _ORDER.match(t) or _AN_ORDER_ANYWAY.match(t) or not _NO_ORDER.search(t):
        return text
    someone_else = re.search(r"\b(?!i\b)\w+ (?:just )?(?:said|says|told|tells|asked|asks|wants|wanted)\b", t)
    return clauses[-1] if len(clauses) > 1 and not someone_else and _ORDER.match(clauses[-1].lower()) else None


# These need your full attention, one at a time: never together with another wish.
_ALONE = {"repeat", "webcheck", "pccheck", "dictate", "lab", "routine_timer", "routine", "copied", "screen", "messages", "quiz", "translate",
          "file", "tutor", "news", "disk", "clear_reminders", "click"}
_FILLER = re.compile(rf"(?:(?:thanks?|thank you|please|okay|ok|hey|hi|hello|yes|yeah|no|nope|wait|sorry|actually|well|so|um+|uh+|{CALLED})(?: |$))*")
# What comes after these is yours, with every "and" in it: "text Anna I'm late and lock the door"
_YOUR_WORDS = re.compile(_POLITE + r"(?:text|send|message|write|type|dictate|say|spell|translate|search|google|youtube|look up|ask|tell (?!me\b)|"
                         r"call|remember|forget|(?:don't|do not|never) forget|my name|(?:take |make |add )?(?:a |this )?note)\b")
_REMEMBERS = re.compile(_POLITE + r"(?:remember|forget|(?:don't|do not|never) (?:forget|remember)|my name|i'?m called|i am called|delete (?:my|your) memory)\b|"
                        rf".*\bcall me (?!(?:{'|'.join(NOT_NAMES)})\b)[a-z]")
_SETS_A_TIME = re.compile(r"(?:remind me|wake me|(?:(?:set|put|make|start|add) )?(?:me )?(?:an?|another|the|my) (?:new )?(?:alarm|timer|reminder))\b")
_NEXT_WISH = re.compile(rf"((?:[.!?;,]+\s+|[,?]?\s+(?:and|then)\s+)(?:(?:and|then|also|please)\s+)*)(?=(?:{_VERB}|what|how|(?:an?|another) (?:alarm|timer|reminder))\b)", re.I)


# "Take a screenshot. Then send it to my Telegram, to me, I mean." is one wish, and one new picture: the saved file may not be there yet
_SHOT_TO_PHONE = re.compile(r"\b(?:take|capture|grab)(?: me)?(?: (?:a|an|another|the|one))?(?: new| quick| more)? (?:screen ?shot|screw ?shot|screen ?shut|picture of (?:my|the) screen|"
                            r"(?P<photo>(?:photo|picture|pic|selfie|image) (?:with|from|through|using|on) (?:(?:my|the) )?(?:(?:laptop|computer|pc)(?:'s)? )?(?:web ?cam(?:era)?|camera)))"
                            r"(?: (?:from|of|on) (?:my |the )?(?:laptop|computer|pc))?"
                            r"[.,!]?\s+(?:(?:and|then|also|now|please),?\s+)*sen[dt] "
                            r"(?:(?:it to me|me it|me that|it|that|this|me)(?: (?:to|on|via) (?:my |the )?(?:phone|telegram|mobile|cell))?|to me|(?:to|on|via) (?:my |the )?(?:phone|telegram|mobile|cell))"
                            r"(?:,? to me)?(?:,? i mean)?(?:,? please)?(?=\s*(?:$|[.,!?;]|(?:and|then)\b))", re.I)
_NOT_NOW = re.compile(r"\b(?:remind(?:er)?|don't|do not|never|how|when|said|says|add|tasks?|to[- ]?do|list|search|look up|ask|forget)\b", re.I)      # in the same sentence
_SOMEBODYS_WORDS = re.compile(r"\b(?:text|message|write|type|dictate|say|saying|tell (?!me\b)|notes?|remember|spell|translate|voicemail)\b", re.I)      # anywhere before it


def _tidy(s: str) -> str:
    return re.sub(rf"^(?:hey )?{CALLED}\s+", "", re.sub(r"[^\w\s':]|:(?!\d)", "", s.lower()).strip())


_AFTER_A_SONG = ("pause", "mute", "unmute", "stop", "louder", "quieter")


def _goes_on(before: str, piece: str) -> bool:
    """Whether `piece` still belongs to the wish before it: "remind me at 5 to buy milk" + "set the table"."""
    if re.fullmatch(_OOPS, before):                      # "sorry, set an alarm for 8"
        return True
    if re.search(r"\bremind", before):
        return not _SETS_A_TIME.match(piece)
    if re.match(rf"{_POLITE}(?:add|put)\b", before):
        return not re.search(r"\blist\b", before) and bool(re.search(r"\blist\b", piece))      # "add call mom and send the letter to my list"
    title = re.match(rf"{_POLITE}play (?!(?:(?:some|the|my) )?(?:music|songs?)$)", before)
    return len(piece.split()) == 1 and bool(title) and piece not in _AFTER_A_SONG      # "play Give and Take"


# "turn up the volume and brightness", "set volume and brightness to 50"
_BOTH = re.compile(r"\b((?:turn|set|put|raise|lower|increase|decrease|reduce)(?: up| down)?) ((?:the |my )?(?:volume|sound|brightness)) and ((?:the |my )?(?:volume|sound|brightness))((?: up| down)?(?: (?:to|by|at) [\w%]+(?: percent)?)?)(?=\s*(?:$|[.,!?;]|(?:please|now|for me|a (?:little )?bit)\b))", re.I)


def _one_recording(both: str, remote: bool) -> bool:
    """"Film a 5 second video and send it to me" is one wish."""
    import phone_files
    return any((phone_files.parse(both, where) or ("",))[0] in ("photo", "video", "sound") for where in {remote, True})


def _wishes(text: str, remote: bool) -> list:
    """What you said, one wish at a time. remote: from the phone, so nothing may be forgotten while reading it."""
    found = []
    ends = r"(?<=[a-z0-9])[.!?]+\s+(?=[A-Z])"
    if text == text.lower():                             # typed without capitals: the next word must be one that starts a wish
        ends = rf"(?<=[a-z0-9])[.!?]+\s+(?=(?:{_VERB}|what|how)\b)"

    def one_picture(shot):                               # never in what Anna gets, or in a task or reminder
        before = text[:shot.start()]
        if _SOMEBODYS_WORDS.search(before) or _NOT_NOW.search(re.split(r"[.!?]\s", before)[-1]):
            return shot[0]
        return ("S" if shot[0][0].isupper() else "s") + ("end me a photo from my camera" if shot["photo"] else "end me a screenshot")        # a capital starts a new sentence below

    text = _SHOT_TO_PHONE.sub(one_picture, text)
    if not _YOUR_WORDS.match(_tidy(text)):
        text = _BOTH.sub(r"\1 \2\4 and \1 \3\4", text)
    if not _YOUR_WORDS.match(_tidy(text)):               # "tell Anna I'm late, sorry" is all for Anna
        ends += rf"|[.!?;,]+\s+(?={_OOPS})"
    for sentence in re.split(ends, text.strip()):
        pieces = [sentence] if _YOUR_WORDS.match(_tidy(sentence)) else _NEXT_WISH.split(sentence)
        whole = [pieces[0]]
        for glue, piece in zip(pieces[1::2], pieces[2::2]):
            site = re.fullmatch(rf"{_POLITE}open (?:up )?(youtube|spotify)", _tidy(whole[-1]))
            if site and re.match(r"play\b" if site[1] == "spotify" else r"(?:play|search|find|look up)\b", _tidy(piece)) \
                    and not re.search(r"\bon (?:youtube|spotify)\b", _tidy(piece)):
                song, *more = _halves(piece.rstrip(" .!?"), remote)
                whole[-1:] = [f"{song} on {site[1]}", *more]          # "open YouTube and play Hello": there, not on Spotify
            elif _goes_on(_tidy(whole[-1]), _tidy(piece)) or re.match(r"send\b", _tidy(piece)) and _one_recording(whole[-1] + glue + piece, remote):
                whole[-1] += glue + piece
            else:
                whole.append(piece)
        for piece in whole:
            if len(found) > 1 and re.fullmatch(_OOPS, found[-1]):
                piece = f"{found.pop()}, {piece}"        # "No" + "wait, at 6"
            found += _each_time(piece)
    return [w for w in found if _tidy(w)]


# The verb of "turn off the music and the keyboard light" counts for both.
_SHARED = re.compile(_POLITE + r"((?:turn|switch) (?:on|off)|open|close|start|stop|show(?: me)?|cancel|delete|clear)\b")
# A message is sent at once, so Turtle never guesses where it ends: "text Anna I'm late and set a timer".
_WHERE_IT_ENDS = "I'm not sure where your words end, so I sent and did nothing. Please say each wish on its own."
_AND_A_TIME = re.compile(rf"\b(?:and|then) (?:(?:and|then|also|please) )*{_SETS_A_TIME.pattern}")


def _halves(wish: str, remote: bool) -> list:
    """
    Not every wish starts with a verb we know: "set a timer for 5 minutes and louder". If both halves are wishes on
    their own and the answer to the whole does less than both, there are two. "Note buy milk and turn left" is one:
    the "and" is in its text.
    """
    def does(words):                                     # reading "remember that..." would already store it
        reply = None if _REMEMBERS.match(_tidy(words)) else quick_reply(words, remote, _split=False)
        return reply and (reply[1] or [{"type": "words", "text": reply[0]}])

    def is_order(words):
        return any(rx.match(_tidy(words)) for rx in (_REMEMBERS, _ORDER, _QUESTION))

    def kinds(actions):
        return {action["type"] for action in actions or []}

    def words(actions):                                  # what you said yourself: a note, a title, a name
        return " ".join(str(value) for action in actions or [] for key, value in action.items() if key in ("text", "say", "query", "name", "topic", "what"))

    glues = list(re.finditer(r",?\s+(?:and|then)\s+(?:(?:and|then|also|please)\s+)*|,\s+(?!and\b|then\b)", wish, re.I)) if len(wish) < 200 else []
    whole = does(wish) if glues else None
    if any(action.get("open") for action in whole or []):              # "open Spotify and like this song" is one action
        return [wish]
    if glues and re.match(r"send\b", _tidy(wish[glues[0].end():])) and _one_recording(wish, remote):
        return [wish]
    for glue in glues:
        first, second = wish[:glue.start()], wish[glue.end():]
        if kinds(whole) in ({"play_music"}, {"calendar"}) and (len(second.split()) > 1 or _tidy(second) in _AFTER_A_SONG):       # "play some jazz and turbo mode"
            after = does(second)
            if after and kinds(after) <= {"laptop", "media", "fun", "calendar"} and all(a.get("do") != "keyboard" for a in after):
                return [*_halves(first, remote), *_halves(second, remote)]
        around = re.findall(r"[\w']+", first)[-1:] + re.findall(r"[\w']+", second)[:1]
        in_its_text = r"\b(?:\W+(?:and|then|also|please))*\W+".join(map(re.escape, around))
        if len(around) < 2 or re.search(in_its_text, words(whole), re.I) and around[0].lower() in words(does(first)).lower():
            continue
        if kinds(does(first)) == kinds(whole) and _goes_on(_tidy(first), _tidy(second)):
            continue                                     # "remind me to eat at 5 and play music"
        verb = _SHARED.match(_tidy(first))
        # "Turn off the music and keyboard light", "open Chrome and Spotify"; but "open Spotify and screenshot" takes one
        needs_it = verb and (verb[1].startswith(("turn", "switch")) or re.match(r"(?:the|my|all)\b", _tidy(second)) or not does(second))
        lent = needs_it and not is_order(second) and does(f"{verb[1]} {second}")
        if lent and kinds(lent) != {"sleep"}:            # "turn off the music, please" is not "turn off"
            second = f"{verb[1]} {second}"
        answers = does(first), does(second)
        if all(answers):
            two = whole in answers or not kinds(answers[0] + answers[1]) <= kinds(whole) \
                or kinds(answers[0] + answers[1]) == {"laptop"} and answers[0] != answers[1]          # "volume 30 and brightness 40"
        else:
            two = whole and whole in answers and is_order(second if whole == answers[0] else first)
        if two:
            return [*_halves(first, remote), *_halves(second, remote)]
    return [wish]


# "How do I open Chrome", "tell me how to", "what happens if I": what comes after it is part of the question
_ASKS_HOW = re.compile(r"\bhow (?:to|do|does|did|can|could|would|should|will)\b|^(?:(?:and|so|but|okay|ok|hey|please) )*(?:how|why|where|who|which|what|when|should|do|does|did|is|are|am|"
                       r"can i|could i|may i|(?:will|would) (?!you)\w+)\b")


# The same for everything else, but only where it is surely a question: "what time is it and set an alarm for 7" is two wishes
_HOW_TO = re.compile(r"(?:(?:and|so|but|okay|ok|hey|please|well) )*(?:(?:(?:can|could|would) you )?(?:tell|show|teach|explain)(?: to)?(?: me)? |do you know |i (?:want|need) to know )?"
                     r"(?:how to|how (?:do|can|could|should|would|does|will) (?:i|you|we|one|it|somebody|someone)|why (?:should|do|does|would|did)|should (?:i|we)|(?:when|where) (?:should|can|do|could) (?:i|we)|"
                     r"what (?:happens|will happen|would happen|if)|(?:what is|what's|whats|is there) (?:the |an? )?(?:\w+ )?way to|is it \w+(?: \w+)? to|(?:will|would|does|did) it|"
                     r"i(?: was|'m not| am not| wasn't) (?:just )?(?:going|about|trying) to|i (?:nearly|almost)|i forgot to|imagine|i (?:hate|love|like) (?:it )?when)\b")          # a story


def read_only(text: str, remote=False):
    """What quick_reply would do, without forgetting anything."""
    before, _reading.only = getattr(_reading, "only", False), True
    try:
        return quick_reply(text, remote)
    finally:
        _reading.only = before


def _together(text: str, remote: bool):
    """The wishes of _several. Only when it is clear that all of them are done is something forgotten, and only once."""
    before, _reading.only = getattr(_reading, "only", False), True
    try:
        found = _several(text, remote)
    finally:
        _reading.only = before
    if before or not isinstance(found, tuple):
        return found
    said, actions = found
    for i, action in enumerate(list(actions)):
        if action["type"] == "forgot":
            words, done = forget_reply(action["words"], remote)
            actions[i] = {"type": "answer", "text": words}           # an answer is also heard when another wish speaks for itself
            actions += done
    return said, actions


def _several(text: str, remote: bool):
    """
    "Set a timer for 5 minutes and tell me a joke. Thanks." has two wishes. Returns (words, actions) if all can
    be done directly, None if the brain has to look (nothing is dropped silently), False if it is one wish.
    """
    text = plain_meridiem(text).strip()
    sentences = re.split(r"[.!?]+\s+", text)
    if len(sentences) > 1 and _TAKEN_BACK.fullmatch(_tidy(sentences[-1])):
        return None                                      # "text Anna I'm late. no, don't"

    def has_words(action):
        return action["type"] in ("telegram", "dictate") and bool(action.get("say") or action.get("text"))

    mixed = _YOUR_WORDS.match(_tidy(text)) and _AND_A_TIME.search(_tidy(text))
    if mixed and not _REMEMBERS.match(_tidy(text)) and any(map(has_words, (quick_reply(text, remote, _split=False) or ("", []))[1])):
        return _WHERE_IT_ENDS, []
    pieces = _wishes(text, remote)
    wishes = [half for piece in pieces for half in _halves(piece, remote)]
    if mixed and len(wishes) < 2:
        return None                                      # "remember that I like tea and set a timer"
    if len(wishes) < 2:                                  # rewritten: "open YouTube and play Hello"
        return bool(wishes) and wishes[0] != text and quick_reply(wishes[0], remote, _split=False) or False
    last = _tidy(wishes[-1])
    if _TAKEN_BACK.fullmatch(last) or _FILLER.fullmatch(last) and re.match(r"(?:no|nope|wait|sorry)\b", last):
        return None                                      # "Play music. No." or "... Never mind."

    def understood(part):                                # these change things while they are read: later
        return bool(_REMEMBERS.match(_tidy(part))) or quick_reply(part, remote, _split=False)

    parts = []
    for wish in wishes:
        oops = re.match(_OOPS, wish)
        if not oops or not parts:                        # "Wait. Open Spotify."
            parts.append(wish)
            continue
        instead = wish[oops.end():]                      # "Set an alarm for 7. No, for 8."
        if not (_ORDER.match(_tidy(parts[-1])) or understood(parts[-1])):
            parts.append(instead)                        # nothing to correct: "I'm tired. No, wait, play music."
            continue
        # "No, open Chrome" corrects; the "no" in "No music" doesn't
        if re.search(r"\bno(?:pe)?\s+$", oops[0], re.I) or not understood(instead):
            instead = _another_time(parts[-1], instead)
        if not instead:
            return None
        parts[-1] = instead
    words = [_tidy(p) for p in parts]
    # "Set a timer. Set a timer for 5 minutes." and "Open Spotify. Hey Turtle, open Spotify.": only the last, fuller one
    parts = [p for i, p in enumerate(parts) if not _FILLER.fullmatch(words[i]) and
             not any(f" {words[i]} " in f" {other} " and (j > i or other != words[i]) for j, other in enumerate(words) if j != i)]
    if len(parts) < 2:
        return quick_reply(parts[0], remote, _split=False) if parts else False
    found = [understood(p) for p in parts]
    wanted = [f[1] if isinstance(f, tuple) else [] for f in found]
    if not all(found):
        if len(wishes) == len(pieces):                   # else the answer to one half would hide the other
            if not any(found) or _YOUR_WORDS.match(_tidy(parts[0])):
                return False
            if sum(bool(f or _ORDER.match(_tidy(p)) or _QUESTION.match(_tidy(p))) for f, p in zip(found, parts)) < 2:
                return False
        return (_WHERE_IT_ENDS, []) if any(has_words(a) for some in wanted for a in some) else None
    if any(has_words(a) for some in wanted[:-1] for a in some):
        return _WHERE_IT_ENDS, []
    if len(parts) > 6 or any(a["type"] in _ALONE or str(a.get("do")).startswith("contact_") and not has_words(a) for some in wanted for a in some):
        return None
    found = [quick_reply(p, remote, _split=False) if f is True else f for p, f in zip(parts, found)]
    if not all(found):
        return None
    for part, (_, wanted) in zip(parts, found):
        kinds = {a["type"] for a in wanted or []} - {"answer"}
        if kinds:
            own = next((s for s in sentences if part.strip(" .!?,").lower() in s.lower()), text)
            if _HOW_TO.match(_tidy(own)) or "forgot" in kinds and _ASKS_HOW.search(_tidy(own)):             # "how do I open WhatsApp and delete my chats?" is one question
                return None                              # "How much battery do I have? Delete my chats." are two sentences
    actions = []
    for say, wanted in found:
        for action in wanted or [{"type": "answer", "text": say}]:
            if action not in actions:                    # "Open the music. Play the music." is one wish said twice
                actions.append(action)
    if sum(a["type"] == "play_music" for a in actions) > 1:
        return None
    actions.sort(key=lambda a: a["type"] == "sleep")     # "go to sleep and wake me up at 7": sleep comes last
    return " ".join(say for say, wanted in found if say and wanted), actions


LIST_NAME = re.compile(rf"\W*(?:(?:hey )?{CALLED}\W+)?(?:(?:my|the) )?(to[- ]?do list|to[- ]?dos?|tasks|reminders|alarms|timers|notes|calendar)\W*", re.I)


# "please" can belong to what you say, write, look for or want to hear
_OWN_WORDS = re.compile(rf"(?:(?:hey )?{CALLED} )?{_POLITE}(?:text|message|send|tell (?!me\b)|say|type|dictate|write|note|take (?:a |down )?(?:a )?note|jot|remember|play|put on|search|google|look up|translate|spell|my|i)\b")


# These only tell or show you something, so they may also answer a question
_ONLY_TELLS = {"answer", "dashboard", "tutor", "weather", "web_search", "screen", "news", "selfcheck", "missed", "disk", "messages", "copied", "translate", "webcheck", "pccheck", "repeat", "night_report"}


def quick_reply(text: str, remote=False, _split=True):
    """_quick_reply, but a question is never carried out: "should I open the settings, then lock my laptop?"."""
    found = _quick_reply(text, remote, _split)
    if _split and isinstance(found, tuple) and _HOW_TO.match(_tidy(text)) and not re.search(r"[.!?]\s+\S", text) \
            and any(a["type"] not in _ONLY_TELLS and a.get("do") not in ("read", "list", "show", "when", "status") for a in found[1]):
        return None
    return found


def _quick_reply(text: str, remote=False, _split=True):
    """
    Answer the simplest requests instantly, without asking the AI (saves a few seconds).
    Returns (spoken_reply, actions) or None if the brain should handle it.
    """
    text = said_once(dates_in_digits(fix_misheard(without_sounds(text.replace("\u2019", "'")))))      # phones write don\u2019t with a curly apostrophe
    if remote:                                            # typed in a hurry. At the laptop it may be a word that was heard wrong
        text = re.sub(r"^\W*note (?:that )?(?!(?:down|to|taking|pad|book|this|these|it|that)\b)(?=\w)", "note: ", text, flags=re.I)
        text = "lock my laptop" if re.fullmatch(r"\W*lock(?: (?:now|please|it))*\W*", text, re.I) else text
    if _split:                                            # only the name of a list: you want to hear it
        name = LIST_NAME.fullmatch(text)
        if name:
            text = "what's on my calendar" if name[1].lower() == "calendar" else f"read my {name[1].lower()}"
    import guard
    away = guard.parse(text)                              # "I'm going away, look after my laptop" is one wish
    if away:
        return "", [away]
    import alerts
    asked = alerts.parse(text)                            # "turn off the password alerts" is not "turn off"
    if asked:
        return "", [asked]
    if not remote:                                        # "What is this? Tell me about it." is one question
        import screen
        look = screen.parse_look(re.sub(rf"^\W*(?:hey )?{CALLED}\b", "", text, flags=re.I))
        if look:
            return "", [look]
    text = re.sub(r"^(\W*(?:(?:set|put|turn|make) )?(?:the |my )?(?:volume|sound|brightness)(?: to| at)? \d+(?: ?%| percent)?),? (?=(?:the |my )?(?:volume|sound|brightness)(?: to| at)? \d+)", r"\1 and ", text, flags=re.I)       # "volume 30 brightness 50"
    text = re.sub(rf"^\W*{_POLITE}(?:reset|restart) (?:the |my )?timer (?:to|for|at|with) (?={_SPAN})", "Cancel my timer and set a timer for ", text, flags=re.I)
    text = re.sub(rf"^(\W*{_POLITE})(turn|switch) ((?:(?:all|my|the|of) )*(?:\d{{1,2}}(?::\d\d)?(?: ?[ap]\.?m\.?)? )?(?:alarms?|timers?)) off\b", r"\1\2 off \3", text, flags=re.I)       # "turn my 7 am alarm off"
    text = re.sub(rf"^(\W*{_POLITE})(?:nudge|notify|alert) me (?=(?:at|in|on|tomorrow|every)\b)", r"\1remind me ", text, flags=re.I)
    text = re.sub(rf"^(\W*{_POLITE}(?:cancel|delete|remove) (?:(?:the|my) )?(?:[\w:]+ ){{0,3}}?(alarm|timer|reminder)\b[^.!?]{{0,30}}?,? (?:and|then|and then) (?:set|make|start|create)) (?:a new one|another one|one|a new)(?= (?:for|at|in|on|to)\b)",
                  lambda m: f"{m[1]} {'an' if m[2].lower() == 'alarm' else 'a'} {m[2]}", text, flags=re.I)               # "cancel the 7 am alarm and set one for 8"
    text = re.sub(rf"^(\W*{_POLITE}(?:cancel|delete|remove)) ((?:the |my )?(?:alarm|timer|reminder)) and ((?:the |my )?(?:alarm|timer|reminder))(?=\W*$)", r"\1 \2 and cancel \3", text, flags=re.I)
    text = re.sub(rf"^(\W*{_POLITE}play .+?),? (?:at|with(?: the)?) volume(?: at)? (\d{{1,3}})(?: ?%| percent)?[ .!?]*$", r"\1 and set the volume to \2", text, flags=re.I)
    several = _together(text, remote) if _split else False
    if several is not False:
        return several
    if not _OWN_WORDS.match(_tidy(text)) and not _YOUR_WORDS.match(_tidy(text)):                 # "flip a coin, please"
        text = re.sub(r"^\W*please,? (?=what)|(?<=[\w%])(?:,? please)+[ .!?]*$", "", text, flags=re.I) or text
        # "pause now", "just lock my laptop", "hey, now open Discord for me", but not "remind me to say it right now"
        if not re.search(r"\b(?:remind|remember|forget|task|to-?do|list|calendar|note)", text, re.I) or re.match(rf"\W*{_POLITE}(?:cancel|delete|clear|show|read) (?:all )?(?:my |the )?\w+ ?\w*,? (?:right )?now\W*$", text, re.I):
            text = re.sub(r"^\W*(?:(?:hey|okay|ok|just|now),? )+(?=\w)(?!playing\b|and\b|a\b)|(?<=[\w%])(?<!\bfor)(?:,? (?:(?:right )?now|please|for me))+[ .!?]*$", "", text, flags=re.I) or text
    elif re.match(rf"\W*{_POLITE}play (?:the |my |some )", text, re.I):
        text = re.sub(r",? right now[ .!?]*$", "", text, flags=re.I)                              # "play the next song right now"
    day = rf"(?:{'|'.join(WEEKDAYS)}|today|tomorrow)s?"
    days = list(re.finditer(rf"\b(?:on|every|each|for|remind me|wake me(?: up)?) ({day}(?:(?:, ?(?:and )?| and )(?:on |every )?{day})+)\b", text, re.I)) if re.search(r"\b(?:remind|alarm|wake me)", text, re.I) and (
        not _REMEMBERS.match(_tidy(text)) or re.match(r"(?:please )?(?:don't|do not) (?:let me forget|forget to remind me)\b", _tidy(text))) else None
    days = days[0] if days and len(days) == 1 else None      # with many, each would be split again and again
    if days:                                              # "an alarm for 7 on Monday and Tuesday": one for each day
        each = [quick_reply(text[:days.start(1)] + name + text[days.end(1):], remote, _split=False) for name in re.findall(rf"\b{day}\b", days[1], re.I)]
        if all(one and [a["type"] for a in one[1]] == ["set_reminder"] for one in each) \
                and len({one[1][0]["text"] for one in each}) == 1 and len({one[1][0].get("day") for one in each}) == len(each):       # not "... to ask about the plan on Monday and Tuesday"
            return "", [one[1][0] for one in each]
    t = re.sub(r"[,!?]|\.(?!\w)", "", plain_meridiem(text.lower())).strip()   # keep dots inside "github.com"
    t = re.sub(rf"^(hey )?{CALLED} ", "", t)
    t = fix_misheard(t)
    t = re.sub(r"^lay (the |some |my )?music$", r"play \1music", t)                  # "play" heard as "lay"
    t = re.sub(r"(?<=\w) for me$", "", t)                                       # "open notion for me"
    t = re.sub(r"^(?:i(?:'d| would)? (?:want|like|need) (?:you )?to|i wanna|let's) (?=(?:open|close|launch|start|play|set|turn|show|check|lock|mute|pause|cancel|take|add|search|go)\b)", "", t)
    extra = parse_extras(text)
    if extra:
        return "", [extra]
    import apps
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
    import messages
    mine = messages.parse(re.sub(rf"^\W*(?:hey )?{CALLED}\b", "", text, flags=re.I))
    if mine:
        return "", [mine]
    if re.fullmatch(r"(?:please )?(?:set ?up|start|turn on|connect|open)(?: the| my)? telegram(?: bot)?", t) \
            and not (re.search(r"\bopen\b.* telegram$", t) and apps.has("telegram")):            # "open Telegram" is the app; "open the Telegram bot" is Turtle's bot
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
    forget = (re.fullmatch(rf"(?:please )?(?:forget|remove|delete) (?:the )?(?:telegram )?contact {name}(?:,? please)?", t)
              or re.fullmatch(rf"(?:please )?(?:forget|remove|delete) {name} (?:from|as) (?:my )?(?:telegram )?contacts?(?:,? please)?", t))
    if forget:
        return "", [{"type": "telegram", "do": "contact_remove", "name": forget["name"]}]
    if re.fullmatch(r"(?:please )?(?:who (?:are|is) (?:in )?my|list my|show my|what are my) telegram contacts", t):
        return "", [{"type": "telegram", "do": "contact_list"}]
    # a message to a contact keeps your own capital letters and punctuation
    own = re.sub(rf"^(?:hey )?{CALLED}[\s,]+", "", text.strip(), flags=re.I)
    sep = r"(?:(?:saying|that says|and say|to say|that|:)\s*)"
    send = (re.fullmatch(rf"(?:please )?send {name} an? (?P<voice>voice )?(?:message|note),? ?{sep}(?P<say>.{{1,1500}})", own, re.I | re.S)
            or re.fullmatch(rf"(?:please )?send an? (?P<voice>voice )?(?:message|note) to {name},? ?{sep}(?P<say>.{{1,1500}})", own, re.I | re.S)
            or re.fullmatch(rf"(?:please )?(?:text|message) {name}(?:, ?| |(?=:))(?P<voice>){sep}?(?P<say>.{{1,1500}})", own, re.I | re.S))
    if send and re.fullmatch(r"(?:(?:please|now|for me|again|right now|too|back)\b[ ,.!]*)+", send["say"].strip(), re.I):
        return None                                   # "text mom please": there is no message yet
    if send and (re.match(r"(?:and|&) (?!(?:say|tell|ask)\b)", send["say"], re.I) or re.match(r"[A-Z][a-z]+,? (?:and|&) [A-Z][a-z]+\b", send["say"])
                 or re.match(r"(?:and|&) (?!(?:say|tell|ask|then|also|please|i|i'm|we|you|he|she|they|it|the|a|my)\b)[a-z]+(?:,? (?:that|saying|i|i'm|i'll|we|we're|you|hi|hello|happy|good|thanks|the|my)\b|:)|[a-z]+,? (?:and|&) [a-z]+,? (?:that|saying)\b", send["say"], re.I)
                 or re.match(r"(?:and|&) (?!(?:say|tell|ask)\b)(?:[A-Z][a-z]+\b(?!')|(?i:[a-z]+,? (?:that|saying)\b))", send["say"])
                 or re.fullmatch(rf"(?:please )?send [a-z]+ and [a-z]+ an? .*", own, re.I)):
        return "", [{"type": "answer", "text": "I can send a message to one person at a time. Please say it once for each."}]
    if send and re.match(rf"(?:(?:today|tonight|tomorrow|(?:on |next )?(?:{'|'.join(WEEKDAYS)})) )?(?:at (?:\d{{1,2}}(?::\d\d)?(?: ?[ap]\.?m\b\.?)?|{'|'.join(HOURS)}|noon|midnight)|in (?:about )?(?:{_SPAN}|half an hour|an hour))[ ,]", send["say"], re.I) \
            and re.search(rf"\b{send['name']},? ?{re.escape(send['say'])}$", own.strip(), re.I):
        return "", [{"type": "answer", "text": f"I send messages right away, never later, so I sent nothing. If those words are the message, say: text {send['name'].title()} that, and then the message."}]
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
    wanted = phone_files.parse(own, remote)
    if wanted:
        return "", [{"type": "telegram", "do": wanted[0], "query": wanted[1]}]
    if not remote and (phone_files.parse(own, True) or ("",))[0] in ("photo", "video", "sound"):
        return "", [{"type": "answer", "text": phone_files.ONLY_FOR_THE_PHONE[phone_files.parse(own, True)[0] == "photo"]}]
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
    remembered = forget_reply(t, remote) or (None if remote else memory_reply(t, text))       # these change things while reading them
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
    import agenda
    said = agenda.about_a_day(t)
    if said:
        return said, []
    order = the_order(t, text)
    if order != text:
        if order and _ASKS_HOW.search(t) and any(a["type"] == "forgot" for a in (read_only(order, remote) or ("", []))[1]):
            return None                                  # "should I open it and, um, delete my chats?" asks
        return quick_reply(order, remote, _split=False) if order else None
    m = re.fullmatch(r"(?:(?:can|could|would) you )?(?:please )?(?:open|launch|start|(turn on)) (?:the |my )?(.+?)(?: app)?(?: please)?", t)
    if m and m[2] in media.SITES and apps.has(m[2]):          # WhatsApp, Claude...: the app you installed, not the website
        return f"Opening {m[2]}.", [{"type": "open_app", "name": m[2]}]
    if m and not m[1] and m[2] not in media.SITES and _installed(m[2]):
        return f"Opening {m[2]}.", [{"type": "open_app", "name": m[2]}]
    if re.fullmatch(r"(that's all|never ?mind|go to sleep|stop|goodbye|bye|(no )?thanks?|(no )?thank you|(?:go to |put (?:the |on )?|turn on )?sleep mode)( " + CALLED + ")?", t):
        return "Okay.", [{"type": "sleep"}]
    # Laptop and music commands come first, so "turn off the keyboard light" isn't "turn off" = sleep.
    later = re.match(rf"{_POLITE}(?:remind (?:me|us)|note|(?:set|add|make|create) (?:a|another) (?:new )?reminder)\b", t)          # "remind me at 5 to set brightness 40", "note that brightness 40 is best": not now
    early = None if later else parse_laptop(t) or parse_music_or_web(t)
    if early and early["type"] in ("laptop", "media"):
        return "", [early]
    off = parse_alarm_off(t)                    # before "turn off" = go to sleep
    if off:
        return "", [off]
    # "Turn off", "shut up", "be quiet", "stop listening"... anywhere in a short sentence = go to sleep.
    about_it = re.match(r"(what|how|why|when|where|who|does|do|is|are)\b", t) or \
        re.search(r"\bmean(s|ing)?\b|\b(don't|do not) (want (to|you to) )?(go|turn|stop|be|shut)\b", t)
    if not later and len(t.split()) <= 8 and not about_it and re.search(
            rf"\b(turn (it )?off(?=$| (?:now|then|for now|please|again|yourself|thanks?|thank you|{CALLED})\b)|shut up|be quiet|go away|stop (it|talking|listening)|leave me alone|"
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
        own = re.search(r"[^\w\s,.!?]*" + r"\W+".join(map(re.escape, re.findall(r"\w+", reminder["text"]) or ["\0"])) + r"[^\w\s,.!?]*", text, re.I)        # keep your capitals and commas: "call Sam"
        if own:
            reminder["text"] = re.sub(r",\s*(?:thanks|thank you)$", "", own[0], flags=re.I) or own[0]
        return "", [reminder]
    question = asks_when(t, text) if _split else None
    if question:
        return "", [question]
    action = None if later else parse_laptop(t) or parse_music_or_web(t)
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


_ONES = {name: n for n, name in enumerate("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 1)}
_TENS = {name: n * 10 for n, name in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}


def _level_in_digits(t: str) -> str:
    """"volume twenty five" -> "volume 25"."""
    t = re.sub(r"\b(?:a|one) hundred\b", "100", t)
    t = re.sub(rf"\b({'|'.join(_TENS)})(?:[ -]({'|'.join(list(_ONES)[:9])}))?\b", lambda m: str(_TENS[m[1]] + _ONES.get(m[2], 0)), t)
    return re.sub(rf"\b({'|'.join(_ONES)})\b", lambda m: str(_ONES[m[1]]), t)


def parse_laptop(t: str):
    """
    Laptop controls, understood exactly:
      "volume 40", "set the volume to 70 percent", "mute", "brightness 50", "make the screen brighter",
      "turbo mode", "switch to silent mode", "turn off the keyboard light", "keyboard light high"
    """
    t = re.sub(r"\b(please|for me|on my laptop|of my laptop|my laptop's|the laptop's)\b", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if re.search(rf"\b(?:in (?:about )?(?:{_SPAN}|half an hour|an hour)|(?:at|until|till) \d{{1,2}}(?::\d\d)? ?[ap]\.?m\b|for {_SPAN})|\bto \d+(?: ?%| percent)? at \d", t) or re.search(r" at \d{1,2}(?::\d\d)?$", t) and not re.search(r"\b(?:brightness|volume|sound|keyboard)\b", t):
        return None                                  # "dim the screen in 5 minutes": later, and 5 is no brightness
    if re.search(r"\b(?:volume|sound|brightness)\b", t):
        t = _level_in_digits(t)
        if "keyboard" not in t:
            t = re.sub(r" (?:by )?(?:a|\d+) (?:levels?|notch(?:es)?|steps?)\b", "", t)         # "up one notch": no number to set
    step = re.fullmatch(r"(?:(?:can|could) you |i want |now |and |okay |ok )*(?:(?P<verb>turn|raise|increase|lower|decrease|reduce) )?(?:(?P<way>up|down) )?(?:the |my |laptop |system |screen )*"
                        r"(?P<what>volume|sound|brightness)(?: level)?(?: (?P<way2>up|down))?(?P<by> by)? (?P<n>\d{1,3}) ?(?:%|percent)?", t)
    if step and (step["way"] or step["way2"] or step["verb"] not in (None, "turn")) and (step["by"] or not step["verb"] or int(step["n"]) <= 30 and (step["way"] or step["way2"])):
        less = "down" in (step["way"], step["way2"]) or step["verb"] in ("lower", "decrease", "reduce")          # "up by 20", not "up to 20"
        return {"type": "laptop", "do": "brightness_change" if step["what"] == "brightness" else "volume_change", "value": -int(step["n"]) if less else int(step["n"])}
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
    if re.fullmatch(r"(?:show|open)(?: me)? your (?:(?:old|all) )?interfaces?", t):
        return {"type": "dashboard", "show": True}
    if re.fullmatch(r"(?:laptop|computer|pc|system) (?:status|health)|how(?:'s| is) my (?:laptop|computer|pc)(?: running| going)?", t):
        return {"type": "dashboard", "show": True}
    if re.search(rf"\b(dashboard|system (monitor|status|stats)|how('s| is) my (laptop|computer|pc) doing|"
                 rf"(cpu|gpu|ram|memory|processor) (usage|load|percentages?)|how much (ram|memory|cpu)|"
                 rf"(laptop|computer|pc|system) {numbers}|{numbers} (of|on|for) (my |the )?(laptop|computer|pc))\b", t) \
            or re.fullmatch(rf"((show|open)( me)? )?(the |my )?{numbers}|what('s| is| does) the usage|"
                            rf"(show|open|check)( me)?( the| my)? (cpu|gpu|ram|processor|graphics card|memory)", t):
        return {"type": "dashboard", "show": True}
    # --- performance modes (ASUS Armoury Crate modes)
    if re.fullmatch(r"(?:(?:can|could) you )?(?:turn|switch) off (?:the )?(?:turbo|game|gaming|silent|quiet|performance) mode|(?:turn|switch) (?:the )?(?:turbo|game|gaming|silent|quiet|performance) mode off|"
                    r"(?:disable|stop|leave|exit) (?:the )?(?:turbo|game|gaming|silent|quiet|performance) mode", t):
        return {"type": "laptop", "do": "mode", "value": "balanced"}
    # Only "... mode" / "... profile", or a clear order ending in the mode's name. Never a question.
    modes = r"(turbo|game|gaming|silent|quiet|performance|balanced)"
    ask = r"(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you |i want |give me )?"
    m = (re.fullmatch(rf"{ask}(?:(?:switch|set|put|turn on|activate|enable|go|change|use)\b.*?)??(?: ?the )? ?"
                      rf"({modes[1:-1]}|windows) (?:mode|profile)(?: on)?", t)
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
        if value is not None and value <= 3 and "%" not in t and "percent" not in t:                        # "keyboard brightness 2": it has three steps
            return {"type": "laptop", "do": "keyboard", "value": value}
        if value is not None and re.search(r"\bbrightness|bright|percent|%|light|lights|backlight\b", t):
            return {"type": "laptop", "do": "keyboard", "value": max(0, min(3, round(min(value, 100) / 100 * 3)))}
        level = (1 if re.search(r"\b(low|dim|dimmer|lowest|darker)\b", t) else
                 2 if re.search(r"\b(medium|middle|mid|half)\b", t) else 3)
        return {"type": "laptop", "do": "keyboard", "value": level}
    # --- "turn the brightness all the way up", "lowest volume"
    m = re.fullmatch(r"(?:(?:can|could) you )?(?:please )?(?:(?:turn|put|set|make) )?(?:up |down )?(?:the |my )?(?:(highest|lowest) )?(brightness|screen|volume|sound|music|it)?"
                     r"(?: (?:(?:all the way|fully) (up|down)|(?:up )?to the (max(?:imum)?)|as (bright|loud|dark|quiet) as possible))?(?: please)?", t)
    if m and any(m.group(1, 3, 4, 5)) and (m[2] or m[5]):
        low = m[1] == "lowest" or m[3] == "down" or m[5] in ("dark", "quiet")
        if m[2] in ("brightness", "screen") or m[5] in ("bright", "dark"):
            return {"type": "laptop", "do": "brightness", "value": 5 if low else 100}
        return {"type": "laptop", "do": "volume", "value": 0 if low else 100}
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
    if value is not None and re.fullmatch(r"(?:max(?:imum)?|full|half|minimum) (?:volume|sound)", t) or value is not None and re.fullmatch(
            r"(?:(?:can|could) you |i want |now |and |okay |ok )?"
            r"(?:(?:set|put|turn|change|make|raise|lower|increase|decrease|reduce) )?(?:up |down )?"
            r"(?:the |my |laptop |system )*(?:volume|sound)(?: level)?(?: up| down)?(?: (?:to|at))?"
            r"(?: a)? [a-z0-9]+ ?(?:%|percent)?", t):
        return {"type": "laptop", "do": "volume", "value": value}
    if re.fullmatch(r"unmute(?: (?:the|my))?(?: sound| volume| laptop| computer)?|turn (?:the )?(?:sound|volume) (?:back )?on|turn (?:back )?on (?:the )?(?:sound|volume)", t):
        return {"type": "laptop", "do": "unmute"}
    if re.fullmatch(r"mute(?: it)?(?: (?:the|my))?(?: sound| volume| laptop| computer)?|turn (?:the )?(?:sound|volume) off|turn off (?:the )?(?:sound|volume)", t):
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
    if re.match(r"(?:can you |could you |please |just )*(?:play|put on)\b", t):         # "play Please Please Me by the Beatles"
        t = re.sub(r"(?<!please)(?<!play) (?:please|for me|right now)$", "", t)
    else:
        t = re.sub(r"\b(please|for me|right now)\b", "", t)
    t = re.sub(r"^(so|okay|ok|and|now|um|uh|hey|yeah|well|then)\b ?", "", t.strip())
    # "please play the next song" is not a song with that name
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\b((?:next|previous|last) (?:song|track|one)) now$", r"\1", t)
    t = re.sub(r"^(?:(?:can|could|would|will) you |please |just )+(?=(?:(?:play|put on|turn on|go to|skip to|jump to) )?(?:the )?(?:next|previous|last|skip)\b)", "", t)
    t = re.sub(r" (com|org|net|io|ai|co|dev|uk|edu|gov)\b", r".\1", t)    # "github com" -> "github.com"
    t = re.sub(r"\s+", " ", t).strip()
    if re.search(r"\b(?:volume|sound)\b", t):
        t = re.sub(r" (?:by )?(?:an?|one|two|three|four|five|\d) (?:levels?|notch(?:es)?|steps?)$", "", t)
    # --- not now, but later: that isn't possible, and starting it now would be wrong
    late = rf"(?:in (?:about )?(?:{_SPAN}|half an hour|an hour)|at \d{{1,2}}(?::\d\d)?(?: ?[ap]\.?m\.?)?|at (?:{'|'.join(HOURS)})|(?<=\bmusic )(?:(?:tomorrow|tonight|this)(?: (?:morning|afternoon|evening|night))?|later(?: on| today)?|at (?:noon|midnight))|(?<=\bjazz )(?:tomorrow|later|tonight)|(?:when|once|after|as soon as) (?:(?:the|my) (?:\w+ )?(?:timer|alarm)\b.*|i (?:wake up|get up|get home|am home|come home|finish)))"
    play = r"(?:play\b|(?:put on|turn on|start) (?=.*\b(?:some|music|songs?|playlist|spotify)\b))"
    if re.fullmatch(rf"(?:(?:can|could) you )?{play}.*? {late}|(?:{late}|(?:tomorrow|tonight|later)(?: (?:morning|afternoon|evening|night))?),? {play}.*", _plain_times(t)):
        return {"type": "answer", "text": "I can't start music later, only right away. I can remind you then, if you like."}
    # --- music controls
    if re.fullmatch(r"(?:play |put on )(?:(?:something|anything) else|another one)|(?:play |put on )?(?:a |some |the )?(?:different|other|another) (?:song|track|music)|(?:change|switch)(?: the| this)? (?:song|track|music)", t):
        return {"type": "media", "key": "next"}
    if re.fullmatch(r"(?:turn )?(?:the |my )?(?:music|song) off", t):
        return {"type": "media", "key": "play_pause_off"}
    level = re.fullmatch(r"(?:turn (?:it|the music|music|the volume|the sound|the song) (?:up|down)|set (?:the )?music volume) to (\d{1,3})(?: ?%| percent)?", t)
    if level and int(level[1]) <= 100:
        return {"type": "laptop", "do": "volume", "value": int(level[1])}
    t = re.sub(r"^(?:make |turn )?(?:the )?music (louder|quieter)$", r"\1", t)
    if re.fullmatch(r"(?:(?:can|could) you )?(?:please )?(?:(pause|stop|turn off|mute)( the| my)? (music|song|spotify|video)|pause( it)?|stop playing(?: (?:the |my )?(?:music|songs?|spotify))?)", t):
        return {"type": "media", "key": "play_pause_off"}
    if re.fullmatch(r"(resume|continue|unpause|keep playing)( the| my)?( music| song| spotify)?", t):
        return {"type": "play_music", "query": ""}
    t = re.sub(r"^(?:a (?:bit|little) (?=louder|quieter))|(?<=[a-z]) a (?:little )?(?:bit|little)$", "", t) if re.search(r"\b(?:up|down|louder|quieter)\b", t) else t
    if re.fullmatch(r"(next|skip)( this| the)?( song| track| one| music)?|(play|put on|turn on|go to|skip to|jump to)( the)? next (song|track|one|music)", t):
        return {"type": "media", "key": "next"}
    if re.fullmatch(r"previous|(?:(?:play|put on) )?(?:the )?(previous|last|go back( to the| one| a)?( previous)?)( song| track| one(?<=previous one))(?: again)?", t):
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
    m = re.fullmatch(r"(?:can you |could you |please |just )*(?:play|put on)(?: me(?! and\b))? (?:the song |the video )?(.+?)"
                     r"(?: (?:in|on|from|with) (?:the )?(spotify|youtube)(?: app)?)?", t)
    if m and m.group(1) not in ("it", "that", "this", "again", "something") \
            and not re.search(r"\bwith me\b|^(?:a )?(?:game|games|chess)\b|^(?:is|are|was|were|by ear)\b", m.group(1)) \
            and not re.search(r"\bput on (?:the |my |your |a |some )?(?:(?:silent|dark|light|night|quiet|turbo|focus|study|work|gaming|airplane|flight|power|performance|sleep|battery|balanced)\b.* mode\b|(?:lights?|kettle|jacket|coat|shoes|clothes|glasses|headphones|subtitles|captions)\b)", t):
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
    if m and next(g for g in m.groups() if g) in ("it", "that", "this", "for it", "for that", "for this"):
        return None                                  # the AI knows what you were talking about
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
    m = re.fullmatch(r"(?:take|make|add|write)(?: down)?(?: a)? note(?: (?:that|which) says| that| saying| to)?[\s,:]+(.+)|note (?:down|to self)(?: that)?[\s,:]+(.+)|note\s*[:,]\s*(.+)|(?:jot|write) down(?: that)?[\s,:]+(.+)",
                     raw, re.IGNORECASE)
    if m:
        note = next(g for g in m.groups() if g)
        if re.fullmatch(r"(?:of |about )?(?:this|that|it|them)|(?:in|on|with) (?:notion|word|notepad|onenote|my phone)", note.strip(" .!?"), re.I):
            return None                          # "make a note of this": of what?
        return {"type": "note", "do": "add", "text": note}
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
    m = re.fullmatch(rf"(?:(?:start|begin|set)(?: a| the| my)? )?focus(?: mode| session| timer| time)?(?: (?:for|of) (?P<long>{_SPAN}|an hour(?: and a half)?|half an hour))?", low)
    if m and (m["long"] or "mode" in low and low != "focus mode"):
        long = {"an hour": 60, "an hour and a half": 90, "half an hour": 30}.get(m["long"]) or (_minutes(m["long"]) if m["long"] else 25)
        return {"type": "focus", "minutes": max(1, min(180, round(long)))}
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
        typed = re.fullmatch(r"(.+?),? (?:and |then |and then )(?:press|hit|tap|push) (?:the )?(?:enter|return)(?: key)?[ .!]*", m.group(1), re.I | re.S)
        return {"type": "dictate", "text": typed.group(1), "enter": True} if typed else {"type": "dictate", "text": m.group(1)}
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
    import units
    if units.answer(low):
        return {"type": "answer", "text": units.answer(low)}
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
    daily = r"(?:every ?day|daily|every (?P<part>morning|evening|night)|(?P<weekdays>every week ?day|on weekdays)|(?P<weekends>every weekend|(?:on|at) weekends))"
    stop = r"(?:stop|cancel|remove|turn off)"
    m = (re.fullmatch(rf"{stop}(?: the| my)? (?:timed|daily)(?: the| my)? (?P<name>{known}) mode", t)
         or re.fullmatch(rf"{stop}(?: the| my)? (?P<name>{known}) mode (?:every ?day|daily)", t))
    if m:
        return {"type": "routine_timer", "do": "stop", "name": m["name"]}
    start = rf"(?:(?:start|activate|turn on|run|set|schedule) )?(?:my |the )?(?P<name>{known}) mode"
    at = r"at (?P<hour>\d{1,2})(?::(?P<minute>\d\d))? ?(?P<ampm>[ap]\.? ?m\.?)?"
    words = _plain_times(t)
    m = re.fullmatch(rf"{start} {daily} {at}", words) or re.fullmatch(rf"{start} {at} {daily}", words)
    if not m and re.fullmatch(rf"{start}(?: (?:tomorrow|today|tonight|(?:on |every )?(?:{'|'.join(WEEKDAYS)})s?))? {at}(?: (?:tomorrow|today|tonight|(?:on |every )?(?:{'|'.join(WEEKDAYS)})s?))?", words):
        return {"type": "answer", "text": "I can start a mode by itself every day, on weekdays or at weekends, not on one day only. Say, for example: start work mode every day at 8 am."}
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
    repeat = "weekdays" if m["weekdays"] else "weekends" if m["weekends"] else ""
    return {"type": "routine_timer", "do": "set", "name": m["name"], "at": f"{hour:02d}:{minute:02d}", **({"repeat": repeat} if repeat else {})}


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
    if re.fullmatch(r"how much (?:disk |storage |free )*(?:space|storage) (?:is (?:left|free)|do i (?:still )?have|have i got)(?: left)? (?:on|in) (?:my |the |this )?(?:disk|drive|hard drive|laptop|computer|pc)|how much storage (?:do i have|is|have i got)(?: left)?|"
                    r"(?:how full is|is) (?:my |the )?(?:disk|drive|hard drive|storage)(?: (?:almost )?full)?", t) and t not in ("is my disk", "is the disk", "is disk"):
        return {"type": "disk"}
    if re.fullmatch(r"(?:what(?:'s| is) )?(?:filling|using|taking(?: up)?|eating)(?: up)? (?:my )?(?:disk|storage|hard drive|drive)(?: space)?"
                    r"|how much (?:disk |storage |free )?space (?:do i have|is left|have i (?:got|left))(?: left)?"
                    r"|(?:disk|storage) space|(?:check|show) (?:my )?(?:disk|storage)(?: space)?", t):
        return {"type": "disk"}
    if re.fullmatch(r"how (?:long|much|many minutes) (?:did|have) i (?:focus|focused|study|studied|work|worked)"
                    r"(?: for)?(?: this week| today| lately)?|(?:my )?focus time(?: this week)?", t):
        return {"type": "focus_week"}
    if config.WEATHER_CITY and re.fullmatch(r"((what's|what is|how's|how is|tell me) )?(the )?weather( like)?( today| now)?", t):
        return {"type": "weather"}
    return None


def parse_pc(t: str):
    """Battery, lock, screenshot, closing an app and showing the mascot. Only clear requests count."""
    t = re.sub(r"\b(please|for me|right now)\b", "", t)
    t = re.sub(r"^(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you )?", "", re.sub(r"\s+", " ", t).strip()).strip()
    if re.fullmatch(r"(how much battery( do i have)?( (is )?left)?|(what's|what is|how's|how is|check)( my| the)?( laptop's)? battery( level| percentage| doing)?|"
                    r"((my|the) )?((laptop|computer|pc)('s)? )?battery( level| percentage| status)?|is (it|(my|the) (laptop|computer|pc|battery)) (charging|plugged in))", t):
        return {"type": "laptop", "do": "battery"}
    if re.fullmatch(r"is (my|the) (laptop|computer|pc) locked", t):
        return {"type": "answer", "text": "Yes, the laptop is locked." if pc.locked() else "No, the laptop is not locked."}
    it = r"(?:(?:my |the )?(?:laptop|computer|pc))"
    if re.fullmatch(rf"(?:(?:turn off|shut ?down|switch off|power off|restart|reboot|hibernate|sleep) {it}|(?:turn|switch|shut|power) {it} (?:off|down)|shut ?down|reboot|hibernate|(?:log|sign) (?:me )?(?:out|off)|"
                    rf"put {it} (?:to sleep|in(?:to)? (?:sleep|hibernat\w+)(?: mode)?))(?: now| tonight| (?:in|at|after) [\w: ]{{1,25}})?", t):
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
    of_it = r"(?: (?:from|of|on) (?:my|the|this) (?:(?:laptop|computer|pc)(?: screen)?|screen))?"
    if re.fullmatch(rf"(take|make|do|capture|grab)( me)?( an?| the| another)?( new| quick| full)? ({shot}{of_it}|(?:picture|photo) of (my|the) screen)|{shot}{of_it}|(?:capture|grab|snap)(?: the| my)? screen", t):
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
    t = re.sub(r"(?<=\d)(?=[ap]\.?m\b)", " ", t)                                   # "quarter past 8pm"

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

    ends = rf"(?= *$|[.?!]| to [a-z]| (?:am|pm|a m|p m|in the|at night|tonight|tomorrow|today|please|on|every|each|daily|this|next|{'|'.join(WEEKDAYS)})\b)"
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
                                                               "in the evening": " am" if HOURS[m.group(2)] == 12 else " pm",
                                                               **dict.fromkeys(("at night", "tonight"), " pm" if 5 <= HOURS[m.group(2)] < 12 else " am"),         # "at one at night"
                                                               "a m": " am", "p m": " pm", "am": " am", "pm": " pm"}.get(m.group(3) or "", ""),
               t)
    t = re.sub(r"\b(at|for) (\d{1,2}) ([0-5]\d)\b(?! ?" + UNIT + ")", r"\1 \2:\3", t)
    t = re.sub(r"\b(\d+|" + "|".join(HOURS) + rf") and a half ({UNIT})",
               lambda m: f"{(HOURS.get(m.group(1)) or int(m.group(1))) + 0.5} {m.group(2)}", t)
    return t


def parse_alarm_off(t: str):
    """"Turn off the alarm", "stop all my alarms", "switch off the 5 am alarm" - and nothing longer than that."""
    t = re.sub(rf"\b({'|'.join(HOURS)}) (?=[ap]\.?m\b)", lambda m: f"{HOURS[m[1]]} ", t)                 # "the five am alarm"
    m = re.fullmatch(r"(?:please |can you |could you )?(?:stop|turn off|switch off)"
                     r"((?: (?:all|of|my|the|every|daily|focus|pomodoro|\d{1,2}(?::\d\d)?(?: ?[ap]\.?m\.?)?))*)"
                     r" (alarms?|timers?|reminders?)(?: please)?[.!]?", t)
    if not m:
        other = re.fullmatch(r"(?:please |can you |could you )?(?:(?:turn|switch) off (.*\b(?:timer|reminder)s?\b.*?)|(?:turn|switch) (.*\b(?:timer|reminder)s?) off)(?: please)?[.!]?", t)
        if other and not re.search(r"\b(?:and|when|if|after|before|until|then)\b", t):
            clear = parse_reminder_control(f"cancel {other[1] or other[2]}")
            if clear and clear.get("do") == "cancel":
                return clear
        # names an alarm but says more than we can be sure of: ask, and above all don't just go to sleep
        if re.match(r"(?:please |can you |could you )?(?:turn off|switch off)\b.*\balarms?\b", t) \
                and not re.search(r"\b(and|when|if|after|before|until|then)\b", t):
            if re.search(r"\balarms? (?:except|apart from|but not|but keep)\b|\balarms? (?:at|for|on) (?:tomorrow|\d|noon|midnight|" + "|".join(WEEKDAYS) + ")", t):               # "turn off my alarm at 9 am"
                clear = parse_reminder_control(re.sub(r"(?:turn off|switch off)", "cancel", t, count=1))
                if clear and clear.get("do") == "cancel":
                    return clear
            return {"type": "answer", "text": 'Which alarm? Say "cancel my alarm", "cancel the 7 am alarm" or "cancel all alarms".'}
        return None
    words = m.group(1).split()
    action = {"type": "reminders", "do": "cancel", "kind": m.group(2),
              "what": " ".join(words)}
    if m.group(2) == "alarm" and set(words) <= {"my", "the"}:
        action["just_quiet"] = True            # right after one rang, it means "that noise", not tomorrow's
    return action


def parse_reminder_control(t: str):
    """"What are my reminders", "do I have an alarm for 7", "cancel my alarm", "move my alarm to 8", "cancel the stretch reminder"."""
    if re.fullmatch(r"(what are|what's|list|read|show( me)?|tell me)( all)?( of)?( my| the)? (reminders|alarms|timers)|"
                    r"(do i have|have i got) (any )?(reminders|alarms|timers)( set)?|(my )?(reminders|alarms|timers)", t):
        return {"type": "reminders", "do": "list"}
    if _MOVES.match(t):
        import agenda
        date, m = agenda.day_in_a_period(t)       # "to monday next week": the rest is the same as with "tomorrow"
        if date:
            action = parse_reminder_control(f"{t[:m.start()]}tomorrow{t[m.end():]}")
            return {**action, "day": date.isoformat()} if action and action.get("day") == "tomorrow" else None
    if _MOVES.match(t):                           # "from five to seven" is no 6:55
        t = re.sub(rf"\bfrom ({'|'.join(HOURS)}) to ({'|'.join(HOURS)})\b(?! to\b)", lambda m: f"from {HOURS[m[1]]} to {HOURS[m[2]]}", t)
    digits = _in_digits(t)
    if _MOVES.match(digits):                      # "to 7 o'clock in the morning" -> "to 7 am"
        digits = _in_digits(re.sub(rf"(?<!quarter )(?<!ten )(?<!five )(?<!twenty )\bto (?=(?:{'|'.join(HOURS)})\b)", "at ", t))               # "to seven thirty"
        digits = re.sub(rf"\b(from|of|alarm) ({'|'.join(HOURS)})\b(?! ?{UNIT})", lambda m: f"{m[1]} {HOURS[m[2]]}", digits)      # "from seven to eight"
        digits = re.sub(r"\b(\d{1,2}(?::\d\d)?)(?: ?o'?clock)?(?: (?:in the|at) (morning|afternoon|evening|night)\b| ?o'?clock\b)",
                        lambda m: _morning_or_evening(m.group(1), m.group(2), "alarm", False), digits)
    if re.fullmatch(r"(?:(?:so|and|but|hey) )*(?:(?:do i(?: still)? have|have i(?: got| set)?|have you set|did (?:you|i) set|is there|is) (?:an?|any|the|my)|"
                    r"are there any|are my|(?:what|which|how many)|(?:when|what time|what|when's|what's)(?: is| are)? (?:my|the))(?: next| first| last)? (?:alarm|reminder|timer)s?"
                    rf"(?: (?:is|are|set|on|for|at|do i have|i have|have i set|still|running|already|there|to ring|go off|today|{_DAY}|{_PART_OF_DAY.pattern}|{_TIME}))*+", digits):
        return {"type": "reminders", "do": "list"}
    m = re.fullmatch(rf"{_POLITE}(?:(?:move|change|shift|reschedule|postpone|push|delay|bring)(?: back| forward)? (?:the |my )?|(?:make|put) (?:the |my ))(?P<what>(?:(?!an? |another |new |alarm|reminder|timer).)*?) ?"
                     rf"(?P<kind>alarm|reminder|timer)(?: (?:to|about) (?!{_DAY})(?P<text>[a-z].*?))?(?: (?:at|from|for) (?P<old>{_AT}))?(?: back| forward)?"
                     rf" (?:to|until|till|for|at)?(?: ?(?P<day>{_DAY}))?(?: ?(?:at )?(?P<new>{_AT}))?(?: (?P<later>{_DAY}))?(?: instead)?(?: of {_AT})?(?: please)?", digits)
    if m and (m["new"] or m["day"]):
        day = re.sub(r"^(?:on|this|the) ", "", m["day"] or m["later"] or "")
        if m["old"] and not m["new"] and re.search(rf"\b(?:alarm|reminder|timer) (?:at|for) {_AT} {_DAY}", digits):       # "to seven tomorrow", now "at 7 tomorrow"
            return {"type": "reminders", "do": "move", "kind": m["kind"], "what": m["text"] or m["what"], "at": m["old"], "day": day}
        old = m["old"] or (re.search(rf"instead of ({_AT})", digits) or [None, ""])[1]
        return {"type": "reminders", "do": "move", "kind": m["kind"], "what": old or m["text"] or m["what"], "at": m["new"] or "", **({"day": day} if day else {})}
    m = re.fullmatch(rf"{_POLITE}(?:(?P<verb>push|move|delay|postpone|extend|shift|bring)(?: back| forward)? (?:the |my )?(?P<kind>alarm|reminder|timer)(?: back| forward)?(?: by| for)? {_LONG}(?P<early> earlier)?(?: later| more| longer)?|"
                     rf"(?:add|give me) (?P<more>{_SPAN})(?: more)? (?:to|on|for) (?:the |my )?(?P<name>(?!new |an? )(?:(?:\d+[ -])?[a-z]+ ){{1,3}})?(?P<kind2>alarm|reminder|timer))(?: please)?", digits)
    if m:
        minutes = _minutes(m["long"] or m["more"])
        return {"type": "reminders", "do": "move", "kind": m["kind"] or m["kind2"], **({"what": m["name"].strip()} if m["name"] else {}), "minutes": -minutes if m["early"] or " forward" in digits else minutes}
    m = re.fullmatch(rf"{_POLITE}(?:take|remove|cut) {_LONG} (?:off|from|off of) (?:the |my )?(?P<name>(?:(?:\d+[ -])?[a-z]+ ){{1,3}})?(?P<kind>alarm|reminder|timer)(?: please)?", digits)
    if m:
        return {"type": "reminders", "do": "move", "kind": m["kind"], **({"what": m["name"].strip()} if m["name"] else {}), "minutes": -_minutes(m["long"])}
    m = re.fullmatch(r"how (?:long|much time|much longer)(?: is)?(?: (?:left|remaining))? (?:on|for|in) (?:my |the )(?P<name>[\w.]+[ -](?:hour|minute|second)) timer", t)
    if m:
        return {"type": "reminders", "do": "left", "what": m["name"]}
    if re.fullmatch(r"how (long|much time|much longer)( is| do i have)?( (left|remaining))?"
                    r"( (on|for|until|in)( my| the)? (timer|alarm|focus( timer| session| time)?|next reminder)( is (done|over|up|finished)| goes off| rings| ends| finishes)?)?", t) \
            and re.search(r"left|remaining|timer|alarm|focus|reminder|longer", t):
        return {"type": "reminders", "do": "left"}
    m = re.fullmatch(r"how (?:long|much time|much longer|many minutes)(?: is| are| do i have)?(?: (?:left|remaining))? (?:on|for|until|in) (?:my |the )(?P<name>(?!(?:next|first|last|daily|weekly|morning|evening|\d+)\b)[a-z][\w ]{1,30}?) (?:timer|alarm)(?: is (?:done|over|up|finished)| goes off| rings| ends| finishes)?", t)
    if m:
        return {"type": "reminders", "do": "left", "what": m["name"]}
    m = re.fullmatch(r"(?:cancel|stop|end|finish)(?: the| my)? (focus|pomodoro)(?: session| mode| time| timer)?", t)
    if m:
        return {"type": "reminders", "do": "cancel", "kind": "timers", "what": m.group(1)}
    m = re.fullmatch(r"(?:please |can you |could you )?(?:cancel|delete|remove|clear|stop)(?: (.*?))?"
                     r" ?\b(reminders?|alarms?|timers?)\b(?! reminders?\b)(?: (.*))?", t)              # "my smoke alarm reminder" is a reminder
    if m:
        what = " ".join(part for part in (m.group(1), m.group(3)) if part)
        both = r"(?:(?:all|every|my|the|of|and|reminders?|alarms?|timers?) ?)*"
        if re.search(r"\band\b", what) and re.fullmatch(both, what):            # "cancel all my alarms and reminders"
            kinds = list(dict.fromkeys(re.findall(r"\b(?:reminder|alarm|timer)s?\b", t)))
            kinds.sort(key=lambda k: k.startswith("reminder"))                  # last: what it says about the alarms must still be true
            return {"type": "reminders", "do": "cancel", "kind": " and ".join(kinds), "what": "all" if re.search(r"\b(?:all|every)\b", what) else "my"}
        if re.search(r"\b(?:notes?|lists?|tasks?) and\b|\band (?:all )?(?:my |the )?(?:notes?|lists?|tasks?)\b", what):
            return None
        return {"type": "reminders", "do": "cancel", "kind": m.group(2), "what": what}
    return None


def plain_meridiem(t: str) -> str:
    """"5 p.m." -> "5 pm": the dots otherwise lose the p and the reminder rings at the wrong time."""
    return re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", t, flags=re.IGNORECASE)


# "I said you remind me at 2 p.m., but you didn't": a complaint about a reminder, not a new one
COMPLAINT = re.compile(r"^(?:i (?:said|told you)\b|why\b)|\b(?:you (?:didn'?t|did not|never|haven'?t)|but you)\b")


# "do I have an", "the timer for 5 minutes is over", "how do I set an": about an alarm, not setting one
_ABOUT_ONE = re.compile(r"(?:is|are|was|were|do|does|did|has|have (?:i|you|we)|had|what|which|when|where|why|who|whose|how|if|whether|there|it|that|he|she|they|we|"
                        r"you (?:set|have|had|already|forgot|were|are|put)|i(?:'ve|'m| have| had| already| just| set| made| put| got| heard| missed)|tell|show|check|know)\b")
_HAPPENED = re.compile(r"(?:is|are|was|were|has|had|did|does|rang|rings?|went|goes|go|still|already|never|not|no|but|before|after|until|instead|except|"
                       r"earlier|later|when|if|unless|or|sounds?|sounded|woke|stopped|worked|works|ended|finished|started)\b")
_TOO_OFTEN = re.compile(rf"\bevery (?:other|second|third|few|couple|half|hour|minute|month|year|\d+|{'|'.join(HOURS)})\b|\b(?:hourly|monthly|yearly)\b|"
                        r"\b(?:twice|two times|three times) (?:a|per|every) (?:day|week|month|year)\b")


def _which_day(t: str):
    """
    Takes the day out of a sentence: (how it repeats or None, the day or None, the other words).
      "every monday" ("weekly", "monday")    "on weekdays" ("weekdays", None)    "on december 25" (None, "2026-12-25")
    """
    import agenda
    names = "|".join(WEEKDAYS)

    def belongs_to_the_text(m):                  # "remind me at 5 to prepare for monday"
        before = t[:m.start()]
        return re.search(r"\b(?:to|that|about) [a-z]", before) and re.search(r"\b(?:for|of|about|until|till|since|last|before|after|by|from|and|the|with)\s*$", before)

    def said(words):
        return next((m for m in re.finditer(rf"\b(?:{words})\b(?!')", t) if not belongs_to_the_text(m)), None)

    def rest(m):
        return re.sub(r"\s+", " ", f"{t[:m.start()]} {t[m.end():]}").strip()

    for repeat, words in (("weekdays", r"(?:every|each) (?:week ?day|working day)|(?:on )?(?:weekdays|working days)|"
                                       r"(?:from )?monday (?:to|through|till|until) friday"),
                          ("weekends", r"(?:every|each) weekend|(?:on |at )?weekends"), ("daily", r"every ?day|each day|daily|once a day")):
        m = said(words)
        if m:
            return repeat, None, rest(m)
    m = said(rf"(?:every|each) (?:week on )?({names})|(?:on )?({names})s|every week(?: on ({names}))?")
    if m:
        return "weekly", m[1] or m[2] or m[3], rest(m)
    day, m = agenda.day_in_a_period(t)              # "on friday next week", "the 28th of next month"
    if day and not belongs_to_the_text(m):
        return None, day.isoformat(), rest(m)
    day, m = agenda.date_in(t)                      # before the names of the days: "on monday the 28th", "friday, december 25"
    if day and not belongs_to_the_text(m):
        return None, day.isoformat(), rest(m)
    m = said(r"(?:(?:on )?the )?day after tomorrow|tomorrow")
    if m:
        return None, "day after tomorrow" if "after" in m[0] else "tomorrow", rest(m)
    m = said(rf"(?:(next) |on |this |coming )?({names})")
    if m:
        return None, ("next " if m[1] else "") + m[2], rest(m)
    m = said(rf"in ({_NUMBER}) (day|week)s?")
    if m:
        number = float(m[1]) if m[1][0].isdigit() else NUMBER_WORDS[m[1]]
        return None, (dt.date.today() + dt.timedelta(days=int(number * (7 if m[2] == "week" else 1)))).isoformat(), rest(m)
    m = said("today")
    return None, None, rest(m) if m else t


def _last_rung(minutes: int) -> str:
    """What the last alarm or reminder said, if that was only minutes ago."""
    import missed
    rung = [i["text"] for i in missed.load() if time.time() - i["at"] < minutes * 60]
    return rung[-1] if rung else ""


def parse_reminder(t: str):
    """
    Understand reminders and alarms exactly, without the AI (small AIs are bad at clock maths):
      "remind me to stretch in 20 minutes", "set an alarm for 9 am", "wake me up at 7:30 on weekdays",
      "remind me on december 25 at 3 pm to call mom", "set a timer for 5 minutes"
    Returns a set_reminder action, or None.
    """
    snooze = re.fullmatch(r"(?:please )?snooze(?: (?:it|that|(?:the |my )?(?:alarm|reminder)))?(?: (?:for )?(?:another )?(?:(\d{1,3}|five|ten|fifteen)(?: more)?(?: minutes?)?|(?P<long>half an hour|" + _SPAN + r")(?: more)?))?[.!]?",
                          re.sub(r"\bmore (?=minutes?\b|hours?\b)", "", t.strip().lower()))
    if snooze:
        said = snooze.group(1)
        minutes = {"five": 5, "ten": 10, "fifteen": 15}.get(said) or int(said or 10) or 10
        if snooze["long"]:
            minutes = 30 if "half" in snooze["long"] else _minutes(snooze["long"])
        return {"type": "set_reminder", "text": _last_rung(15) or "Wake up! It's your alarm", "minutes": minutes, "snooze": True}
    t = re.sub(r"\bping me\b", "remind me", plain_meridiem(t))
    if re.match(r"(?:please )?(?:remind me|wake me(?: up)?|set an? (?:alarm|reminder))(?: for| at| on)?(?: [\d:]+(?: ?[ap]m)?)? (?:yesterday|last (?:week|night|month|year))\b(?! ?'s)", t.strip().lower()):
        return {"type": "answer", "text": "That's in the past, so I can't remind you then."}
    t = re.sub(r"^(?:please )?(?:(?:can|could) you )?(?:get me up|i(?:'ve| have)? (?:need|want|have|got|must|should)(?: to)? (?:wake up|get up|be up|be awake)) (?=(?:at|by|on|tomorrow|in) )", "wake me up ", t)
    t = re.sub(r"^(?:please )?(?:(?:don't|do not) (?:let me forget|forget to remind me)|make sure (?:that )?i (?:don't|do not) forget)\b", "remind me", t)
    span = re.fullmatch(rf"((?:please )?remind me )from ({_AT}) (?:to|until|till) ({_AT}),? to (.+)", t)
    if span:                                     # "from 9 to 10 pm" starts at 9 pm, "from 11 to 1 pm" at 11 am
        start, end, half = span[2], span[3], re.search(r"([ap]) ?m$", span[3])
        if half and re.fullmatch(r"[\d:]+", start):
            same = int(start.split(":")[0]) % 12 <= int(re.match(r"\d+", end)[0]) % 12
            start += f" {half[1] if same else 'a' if half[1] == 'p' else 'p'}m"
        t = f"{span[1]}at {start} to {span[4]} until {end}"
    t = re.sub(r"\ba couple(?: of)? (?=minutes|hours|days|weeks)", "2 ", t)
    t = re.sub(rf"\b({_SPAN}) from now\b", r"in \1", t)                    # "10 minutes from now"
    t = re.sub(rf"\b(remind me in (?:\d+|{'|'.join(HOURS)}))(?= to [a-z]|$)", r"\1 minutes", t)      # "remind me in 5"
    if COMPLAINT.search(t.lower()) or not re.search(r"\b(remind\w*|alarms?|timers?|wake me)\b", t):
        return None
    if _MOVES.match(t.lower()) or re.match(r"(?:please |can you |could you )?(?:turn|switch) (?:off\b|(?:my|the) (?!.*\band\b).*\boff\b)", t.lower()):       # you have it already: never a second one
        return None
    if re.search(rf"\bremind me in {_NUMBER} ?(?:minutes )?(?:to|or|-) ?{_NUMBER} (?:minute|hour|second|day)s?\b", t.lower()):
        return None                              # "in five to ten minutes": which of them?
    t = re.sub(r"\b(?:on )?weekday (?=(?:morning|afternoon|evening|night)s?\b)", "weekdays in the ", t)
    part = _PART_OF_DAY.search(t)
    if part:
        t = re.sub(r"\s+", " ", t[:part.start()] + ("every day" if part.group(0).startswith("every") else "") + t[part.end():])       # "ten to nine  tomorrow"
        part = part.group(1) or "night"
    if re.search(rf"\b(?:timer|alarm) (?:for |of )?{_NUMBER} ?(?:to|or|-) ?{_NUMBER} (?:minutes?|hours?|seconds?)\b|\b(?:two|three|four|five|[2-9]) alarms (?:for|at) {_NUMBER}\b", t):
        return None                              # "5 to 10 minutes": which of them?
    t = re.sub(r"(?<!and a )(?<!and )\bhalf(?: a|-a)? minute\b", "30 seconds", t)
    t = re.sub(r"\bhalf an hour\b", "30 minutes", _plain_times(re.sub(r" ?\bo'?clock\b(?! (?:news|show|train|bus|flight|movie|film|meeting|class)\b)", "", t)))
    said = t
    # Take the day words out, so they don't end up inside the reminder's text.
    repeat, day, t = _which_day(re.sub(r"\s+", " ", t).strip())
    if part == "night" and day == "tomorrow" and re.search(r"\b(?:12|[1-4])(?::\d\d)?\b(?! ?[ap]m)", t):
        day = "day after tomorrow"                # "tomorrow night at 1" is already the next day
    t = re.sub(rf"\b({_NUMBER})[- ](minute|min|hour|hr|second|sec)s? timer\b", r"timer for \1 \2s", t)      # "a five minute timer"
    # The first of these words says what it is: "remind me to check the smoke alarm" is no alarm.
    first = re.search(r"\b(remind(?:er|ing)?(?: me)?|alarm|timer|wake me(?: up)?)s?\b", t)
    if not first:
        return None
    kind = "alarm" if first.group(1).startswith(("alarm", "wake")) else "timer" if first.group(1) == "timer" else "reminder"
    before, rest = t[:first.start()].strip(), t[first.end():].strip()
    if re.search(rf"^(?:(?! to [a-z]).)*\b(?:in|of|during) (?:{MONTH_NAMES})\b", t):
        return None                              # "in January remind me at 9 to ...": without a date, so never simply today
    clause = re.split(r"\b(?:so|and|then|but|please|therefore|(?:can|could|will|would) you)\b", before)[-1].strip()      # "I have an exam so set an"
    if _ABOUT_ONE.match(clause):
        return None
    if repeat and kind != "timer" and re.search(rf"\buntil (?:{'|'.join(WEEKDAYS)}|{MONTH_NAMES}|tomorrow|next|the (?:end|\d+(?:st|nd|rd|th)?)|\d+(?:st|nd|rd|th)? (?:of )?(?:{MONTH_NAMES})|christmas|new year|easter)\b"
                                                    rf"|^(?:(?! to [a-z]).)*\bfor (?:the )?(?:next |coming )?{_NUMBER} (?:day|week|month)s?\b|\bfor (?:the next )?{_NUMBER} (?:day|week|month)s?$", said):
        return {"type": "answer", "text": "I can't end a repeating reminder by myself. Say it without the last day, and cancel it when it's over."}
    if _TOO_OFTEN.search(t) or re.search(r"\bevery (?:first|second|third|fourth|last|1st|2nd|3rd|4th)\b", t):
        return {"type": "answer", "text": "I can repeat that every day, on weekdays, at weekends or once a week. "
                                          "Say, for example: remind me every day at 5 pm to drink water."}
    when, about = _when_and_what(rest, kind)
    if not when and before:                      # "in 10 minutes remind me to eat"
        (when, before), about = _when_and_what(before, kind), rest
        if re.match(r"(?:please )?(?:on|in|for|after|before|next|this|the|every|each|until|by)\b", before):
            return None                          # "on my birthday at 9 remind me ...": a day that was not understood
    if not when:
        return None
    if first.group(1) != "remind me" and (_HAPPENED.match(about) or re.search(rf"^(?!to ).*\b{_TIME}", about)):
        return None                              # "the alarm at 7 was too loud"; and a second time is not dropped silently
    far = r"(?:(?:the |over the )?(?:next|this|coming) (?:week|weekend|month|year)|(?:on )?the weekend|the day (?:after|before) \w+|on (?:\w+|\w+'s) birthday|on (?:easter|thanksgiving|eid)(?: day)?|(?:at |by |on )?the (?:end|start|beginning|last day|first day) of (?:the |this |next )?\w+)"
    if re.search(rf"\b{far},? (?:at|by|around) {_AT}|^{far},? (?:please )?(?:remind|wake) me\b|\b{_AT} (?:in |on )?{far}\b", t):
        return None                              # "next week at 7": not understood, so never simply today
    unknown = rf"\b(?:next|weekend|week|month|day|days|today|tomorrow|{'|'.join(WEEKDAYS)}|\d+)s?\b"
    if kind == "alarm" and re.search(unknown, re.sub(rf"\bto (?!{'|'.join(WEEKDAYS)})[a-z].*", "", about)) or kind == "reminder" and re.search(unknown, (re.match(r"(?!to |that |about |of |for )(.{1,40}?) to [a-z]", about) or ["", ""])[1]):
        return None                              # "for the next three days", "next week to call Bob"
    if re.match(r"or \d", about) or kind == "alarm" and re.search(r"\b(?:(?:for|on|at) (?:the |this |next )?(?:week|weekend|month|year)|(?:next|this) (?:week|weekend|month|year)|day (?:after|before)|(?:last|first) day)\b", about):
        return None                              # "at 5 or 6", "for next week at 7": not understood, so never simply today
    if re.search(r"\b(?:on|for) (?:easter|thanksgiving|(?:my|\w+'s) birthday|ramadan|eid)\b" if kind == "alarm" else r"^on (?!time\b|top\b|foot\b)[\w' ]+? to [a-z]", about) and not day:
        return None                              # a day that Turtle doesn't know: never simply today
    what = _what_to_say(about, kind, before)
    if what is None:
        return None
    if "at" in when and kind == "timer" and re.fullmatch(r"\d+", when["at"]):
        when = {"minutes": float(when["at"])}    # "a timer for five" means minutes
    if "minutes" in when:
        return {"type": "set_reminder", "text": what, "minutes": when["minutes"], "timer": kind == "timer"} if when["minutes"] else None
    clock = _morning_or_evening(when["at"], part, kind, bool(day or repeat))
    if not _parse_clock_time(clock):
        return None
    return {"type": "set_reminder", "text": what, "at": clock, **({"repeat": repeat} if repeat else {}), **({"day": day} if day else {})}


# "Remind me to call Mom": a wish without its time. Turtle asks for it, and followup.py puts your answer in.
_NO_TIME = re.compile(r"(?:(?P<reminder>remind me|(?:set|make|add|create)(?: me)? (?:a|another) reminder)"
                      r"|(?P<alarm>wake me(?: up)?|(?:set|make|add|create)(?: me)? (?:an|another|my|the) alarm|i (?:need|want) an alarm)"
                      r"|(?P<timer>(?:set|start|make|create)(?: me)? (?:a|another|the) timer|i (?:need|want) a timer))(?: for| on)?"
                      r"(?P<part> (?:in the |this |at )?(?:morning|afternoon|evening|night)| tonight)?(?P<what> (?:to|about|that) [a-z].*)?")
# ... and what says when in other words: "when I get home", "after lunch", "next month". Or it is no such wish: "what you told me".
_SAYS_WHEN = re.compile(r"\b(?:when|whenever|if|after|before|until|till|once|while|as soon as|later|soon|some ?time|every|each|daily|always|now|yesterday|last|ago|minutes?|hours?|weeks?|weekend|months?|years?|"
                        r"morning|afternoon|evening|night|tonight|noon|midnight|birthday|christmas|easter|new year|you|at (?:breakfast|lunch|dinner|school|sunset|sunrise)|(?:at|in|by|on|around|about|from|for|to|or) \d)\b")


def asks_when(t: str, text: str = ""):
    """The question for "remind me on Friday to call Mom" or "set a timer", or None: no such wish, or it says when in a way that needs the AI."""
    t = re.sub(r"^(?:(?:please|(?:can|could|will|would) you|i(?:'d like| want| need) you to) )+|(?: please| thanks| thank you)+$", "", t.strip())
    repeat, day, bare = _which_day(t)
    bare = re.sub(r" (?:for|on)$", "", bare)
    m = _NO_TIME.fullmatch(bare)
    if not m or _SAYS_WHEN.search(m["what"] or "") or re.fullmatch(r" (?:about|to do) (?:it|that|this|them|those)(?: one| too| as well)?", m["what"] or ""):      # what "it" is, the AI knows
        return None
    kind = m.lastgroup if m.lastgroup in ("reminder", "alarm", "timer") else next(k for k in ("reminder", "alarm", "timer") if m[k])
    what, day = (m["what"] or "").strip(), bool(repeat or day or m["part"])
    if m[kind] not in t or kind == "timer" and (what or day) or kind == "reminder" and not (what or day):
        return None
    own = re.search(re.escape(what), text, re.I) if what else None                       # with your capitals
    return {"type": "reminders", "do": "when", "kind": kind, "start": m[kind], "what": what, "own": own[0] if own else what, "text": t, "bare": bare, "day": day}


def when_question(action) -> str:
    kind = action.get("kind")
    return "For how long?" if kind == "timer" else "At what time?" if action.get("day") else "For what time?" if kind == "alarm" else "When should I remind you?"


# "in the afternoon", "tomorrow evening", "friday morning", "tonight", "every night"
_PART_OF_DAY = re.compile(r"\b(?:in the |this |at |every |(?<=tomorrow )|(?<=day ))(morning|afternoon|evening|night)s?\b(?!')|\btonight\b(?!')")


def _morning_or_evening(clock: str, part, kind: str, on_a_day: bool) -> str:
    """'3' in the afternoon -> '3 pm', '1' at night -> '1 am'. Not said: the next 3 o'clock there is (an alarm: in the morning)."""
    m = re.fullmatch(r"([1-9]|1[0-2])(:[0-5]\d)?", clock)          # not "05:30" or "17", which say it themselves
    if not m:
        return clock
    hour = int(m.group(1))
    if part:
        return clock + (" pm" if {"morning": False, "afternoon": True, "evening": hour != 12, "night": 5 <= hour < 12}[part] else " am")
    if kind != "reminder" or hour == 12:
        return clock
    awake = 6 <= dt.datetime.now().hour < 21
    if on_a_day or awake and hour < 6:           # "at 3" said in the daytime is not in the middle of the night
        return clock + (" pm" if hour < 7 else " am")
    return min((clock + " am", clock + " pm"), key=_parse_clock_time)


_NUMBER = r"(?:\d+(?:\.\d+)?|" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + ")"
_SPAN = (rf"(?:{_NUMBER} (?:hours?|hrs?)(?: (?:and )?{_NUMBER} (?:minutes?|mins?))?(?: (?:and )?{_NUMBER} (?:seconds?|secs?))?|"
         rf"{_NUMBER} (?:minutes?|mins?)(?: (?:and )?{_NUMBER} (?:seconds?|secs?))?|{_NUMBER} (?:seconds?|secs?))\b")
_MOVES = re.compile(rf"{_POLITE}(?:(?:move|change|shift|reschedule|postpone|delay|push|bring)(?: back| forward)?|(?:make|put) (?=the |my )(?!\S+ \S* ?(?:alarm|reminder|timer) (?:on )?for\b)) ?(?:(?!an? |another |new )\S+ ){{0,4}}?(?:alarm|reminder|timer)\b")
_AT = rf"(?:\d{{1,2}}(?::\d\d)?(?: ?(?:am|pm|a m|p m)\b)?|noon|midnight)(?![\d:]|\s*(?:%|{UNIT}))\b"
_TIME = rf"(?>{_SPAN}|{_AT})"
_LONG = rf"(?:the |my )?(?P<long>{_SPAN})"
_CLOCK = rf"(?:around |about |exactly )?(?P<clock>{_AT})"
_DAY = rf"(?:(?:(?:on )?the )?day after tomorrow|tomorrow|every ?day|daily|(?:on |next |this )?(?:{'|'.join(WEEKDAYS)}))\b(?!')"
# "no, for 8", "sorry, 10 minutes", "make it 10"
_OOPS = rf"(?i:(?:(?:no|nope|sorry|wait|oops|i mean|i meant|actually|or rather)\b[\s,.!]*)+(?:make (?:it|that) )?|make (?:it|that) (?=(?:(?:at|for|in) )?(?:\d|(?:{'|'.join(HOURS)})\b)))"


def _in_digits(s: str) -> str:
    """'Set an alarm for seven, and for eight.' -> 'set an alarm for 7, and for 8'."""
    t = _plain_times(re.sub(r"[!?]|\.(?!\w)", "", plain_meridiem(s.lower())).strip())
    t = re.sub(rf"(\band |, |\b(?:at|for) |^)({'|'.join(HOURS)})\b(?! ?{UNIT}| (?:of|more|another|for|at)\b)", lambda m: f"{m.group(1)}{HOURS[m.group(2)]}", t)
    return re.sub(rf"\b({_NUMBER}) and ({_NUMBER}) ({UNIT})\b", r"\1 \3 and \2 \3", t)       # "for 5 and 10 minutes"


def _each_time(s: str) -> list:
    """
    A reminder with two times becomes two: "set alarms for 7, 7:10 and 7:20", "remind me at 5 and at 6 to drink",
    "remind me to eat at 5 and sleep at 10". Everything else stays as it is.
    """
    if not re.search(r"\b(?:remind me|alarms?|timers?|wake me)\b", s, re.I):
        return [s]
    t = re.sub(r"\bremind me (?:twice|(?:two|three|2|3) times),? (?=at |in |on )", "remind me ", _in_digits(s))
    more = r"(?:,? and|,)(?: (?:then|also|again|another one|another|one))? "
    m = re.fullmatch(rf"(?P<kind>.*?\b(?:remind me|alarms?|timers?|wake me(?: up)?)\b)(?P<what>.*?) (?P<times>(?:at|for|in|by) {_TIME}(?:{more}(?:(?:at|for|in|by) )?{_TIME})+)(?P<rest>.*)", t)
    if m:
        what, rest = (re.sub(rf"{_DAY}|{_PART_OF_DAY.pattern}|\btoday\b", "", m[part]).strip(" ,") for part in ("what", "rest"))
        times = [x.group(0) for x in re.finditer(rf"\b(?:(?:at|for|in|by) )?{_TIME}", m["times"])]
        if not (what and rest):
            first = times[0].split()[0]
            half = re.search(r" ?[ap]m$", times[-1])                          # "for 7 and 8 pm"
            count = re.search(r"\b(two|three|four|five|[2-5]) (?=(?:alarms|timers)$)", m["kind"], re.I)           # "two alarms for 7 and 8"
            if count and {"two": 2, "three": 3, "four": 4, "five": 5}.get(count[1].lower(), count[1]) not in (len(times), str(len(times))):
                return [s]
            kind = m["kind"].replace(count[0], "") if count else m["kind"]
            number = lambda x: float(re.search(r"\d+", x).group(0)) if re.search(r"\d", x) else 0
            return [f"{kind}{m['what']} " + (time if re.match("at|for|in|by", time) else f"{first} {time}")
                    + (half.group(0) if half and re.search(r"\d$", time) and number(time) < number(times[-1]) else "") + m["rest"] for time in times]
    when = rf"(?:(?:at|by) {_AT}|in {_SPAN})"
    m = re.fullmatch(rf"(?P<remind>.*?\bremind me)(?P<one> .*?\b{when}.*?)(?:,? and|,? then)(?: then| also| again)? (?P<two>.*?\b{when}.*)", t)
    if not m or re.search(r"\b(?:remind me|alarm|timer|wake me)\b", m["two"]):
        return [s]
    first, then = (re.match(rf"\s*(?:{_DAY} )?{when}", m[part]) for part in ("one", "two"))
    if first and not then:                               # "at 5 to pack and be at the station at 6" is one
        return [s]
    day = re.search(rf"\b{_DAY}", m["one"])
    day = f" {day.group(0)}" if day and not re.search(rf"\b{_DAY}", m["two"]) else ""
    to = "" if then or re.match(r"(?:to|about|that|of)\b", m["two"]) else "to "
    return [m["remind"] + m["one"], f"{m['remind']}{day} {to}{m['two']}"]


def _another_time(before: str, instead: str):
    """'set an alarm for 7' and 'for 8' -> 'set an alarm for 8', or None if `instead` is no time."""
    t, new = _in_digits(before), _in_digits(instead).strip(" ,")
    old = re.search(rf"\b(?P<at>at |for |in |by |to )?(?P<time>{_TIME})", t)
    if not old or not re.fullmatch(rf"(?:(?:at|for|in|by|to) )?(?:{_TIME}|\d+)(?: (?:{_DAY}|{_PART_OF_DAY.pattern}))?", new):
        return None
    unit = re.search(rf" {UNIT}$", old["time"])
    if unit and re.search(r"\d$", new):                  # "for 5 minutes, no, 10"
        new += unit.group(0)
    if not re.match(r"(?:at|for|in|by|to) ", new):
        new = (old["at"] or "") + new
    return t[:old.start()] + new + t[old.end():]


def _minutes(span: str) -> float:
    """'1 hour and 20 minutes' -> 80."""
    minutes = 0
    for amount, unit in re.findall(rf"({_NUMBER}) ({UNIT})", span):
        amount = float(amount) if amount[0].isdigit() else NUMBER_WORDS[amount]
        minutes += amount * 60 if unit.startswith(("hour", "hr")) else amount / 60 if unit.startswith("sec") else amount
    return minutes


def _when_and_what(rest: str, kind: str):
    """
    Takes the time out of what follows "remind me" (or alarm, timer): it stands right at the start
    ("at 6 pm to study for 2 hours") or at the end ("to study for 2 hours at 4 pm"), else in the middle.
    Returns ({"minutes": 20} or {"at": "6 pm"} or None, the other words).
    """
    soon = rf"(?:in|after|of|for){'?' if kind == 'timer' else ''} ?{_LONG}"
    at = rf"(?:at|for|by|on|to) {_CLOCK}" if kind != "alarm" else rf"(?:(?:at|for|by|on|to) )?{_CLOCK}"
    not_for = r"(?!for )" if kind == "reminder" else ""               # "to stretch for 5 minutes" says how long, not when
    ways = (rf"{soon}(?P<after>.*)", rf"{at}(?P<after>.*)",
            rf"(?P<before>.*) {not_for}{soon}(?: please)?", rf"(?P<before>.*) {at}(?: please)?",
            rf"(?P<before>.*?) {soon}(?P<after>.*)", rf"(?P<before>.*?) {at}(?P<after>.*)")
    found = next((m for m in (re.fullmatch(way, rest) for way in ways) if m), None)
    if not found:
        return None, ""
    got = found.groupdict()
    about = " ".join(part.strip() for part in (got.get("before"), got.get("after")) if part and part.strip())
    if got.get("long"):
        return {"minutes": _minutes(got["long"])}, about
    clock = got["clock"].replace("a m", "am").replace("p m", "pm").strip()
    return {"at": {"noon": "12:00 pm", "midnight": "12:00 am"}.get(clock, clock)}, about


def _what_to_say(about: str, kind: str, before: str) -> str:
    """What Turtle says when the time has come."""
    about = re.sub(r"\s+(?:please|okay|ok)$|^(?:please|and|sharp|exactly)\s+", "", about.strip(" .,!?"))
    about = re.sub(r"^(?:not to|to not|to never)\b", "to don't", about)       # never "forget the keys" for "not to forget the keys"
    if kind == "alarm":
        m = re.fullmatch(r"to (.+)", about)
        if m:
            return f"Wake up! {m.group(1)[:1].upper()}{m.group(1)[1:]}"
        plain = (r"(?:new|another|other|loud|quiet|soft|gentle|silent|early|late|quick|smart|daily|weekly|weekday|weekend|repeating|single|normal|regular|usual|good|big|small|short|test|one|first|second|third|last|next|extra|more|"
                 r"me|us|you|it|this|that|now|sure|about|around|today|tomorrow|tonight|morning|afternoon|evening|night|noon|midnight|week|month|time|clock|wake|waking|getting|get|at|on|in|by|to|for|of|with|and|or|if|so|but|until|when|then|sharp|exactly|please|here|every|each|all|the|my|an?)")
        named = re.fullmatch(r"(?:called|named|labell?ed|for) (?:the |my |an? )?([a-z]+(?: (?!at$|for$|on$)[a-z]+)?)(?: at| for| on)?", about) or re.fullmatch(r"(?:please )?(?:set|make|create|add|put)(?: up)? (?:an? |the |my )([a-z]+(?: [a-z]+)?)", before.strip())
        name = named.group(1) if named and not re.search(rf"\b{plain}\b", named.group(1)) else ""
        return f"Wake up! It's your {name} alarm" if name else "Wake up! It's your alarm"
    if kind == "timer":
        about = re.sub(r"\s+for$", "", about)            # "a timer for pasta for 10 minutes"
        m = re.fullmatch(r"(?:for|to|called|named|labell?ed) (.+)", about)
        name = re.search(r"\b(?:a|an|the|my) ([a-z]{3,}(?: [a-z]{3,})?)$", before)
        return (f"Your timer is done: {m.group(1)}" if m and about.startswith("to ") else f"Your timer for {m.group(1)} is done" if m else
                f"Your {name.group(1)} timer is done" if name and name.group(1) not in ("new", "quick", "short", "another", "new quick") else "Your timer is done")
    about = re.sub(r"^(?:for |on |at )?(?:to|that|about|of|for|saying|called|named|labell?ed)\b\s*", "", about)
    if about in ("again", "it", "this", "that", "it again", "that again", "this again"):
        about = _last_rung(60)                   # "remind me again in 10 minutes", just after it rang
        if not about:
            return None                          # the AI knows what "it" is
    if not about:                                # "call mom reminder at 6", "set a homework reminder for 6"
        name = re.fullmatch(r"(?:please )?(?:(?:set|add|make|create|put|give me|schedule|send me)(?: me| up)? (?:an? |the |my )|(?:an? |the |my )?(?!(?:set|add|make|create|put|give|send|schedule|please|i|you|we|can|could|would|will|do|does|did|is|are|there|what|when|which|why|how|no|not|don't|cancel|delete|remove|change|move|show|read|snooze|push|stop|skip|turn)\b))"
                            r"((?!(?:new|another|quick|short|small|little|daily|weekly|second|other|one|next|last|first|just|only|important)\b)[a-z][\w']*(?: [\w']+){0,3})", re.sub(r"^(?:(?:hey|hi|hello|ok|okay|so|well|oh|yes|yeah|um|uh)\b,? ?)+", "", before.strip(), flags=re.I))
        about = name.group(1) if name and not re.search(r"\b(?:an?|the|my|me)$", name.group(1)) else ""
    return about or "Your reminder"


# ------------------------------------------------------------------ run what the brain asked for
def _say_duration(minutes: float) -> str:
    if minutes < 1:
        seconds = round(minutes * 60)
        return f"{seconds} second{'s' * (seconds != 1)}"
    if minutes >= 60 and minutes % 60 == 0:
        hours = int(minutes // 60)
        return f"{hours} hour" + ("s" if hours > 1 else "")
    whole, seconds = divmod(round(minutes * 60), 60)
    if seconds and minutes < 60:                  # "a minute and a half" is not 2 minutes
        return f"{whole} minute{'s' * (whole != 1)} and {seconds} second{'s' * (seconds != 1)}"
    minutes = round(minutes)
    return f"{minutes} minute" + ("s" if minutes != 1 else "")


# main.py fills this in: things only the window side can do (like opening the dashboard).
UI_HOOKS = {}


def _alarm_just_rang() -> bool:
    import missed
    return any(re.search(r"alarm|^wake up\b", i["text"].lower()) and time.time() - i["at"] < 15 * 60 for i in missed.load())


def run_actions(actions, reminders: Reminders):
    """
    Carry out the actions from the brain's reply.
    Returns (sentences to say, should_sleep, replace_reply).
    replace_reply is True when the sentences should be said INSTEAD of the brain's own
    words (e.g. "I'll remind you at 3:30 PM" is more precise than the AI's guess).
    """
    notes, sleep, replace = [], False, False
    before = None                                        # "open Spotify and take a screenshot": the window in front until then
    for action in actions or []:
        if not isinstance(action, dict):
            continue
        action = {key: value for key, value in action.items() if value is not None}       # null from an AI: the same as left out
        kind, already = action.get("type"), len(notes)
        store.start_watching()
        try:
            front = pc.front_handle()
            if before is not None and action.get("do") == "screenshot":
                pc.wait_for_window(before)
                before = None
            if kind == "open_app" and action.get("name"):
                result = open_app(str(action["name"]))
                if result.startswith("Sorry"):
                    notes.append(result)
                    replace = True
                elif before is None:
                    before = front
            elif kind == "open_website" and action.get("url"):
                result = open_website(str(action["url"]))
                if result.startswith("Sorry"):
                    notes.append(result)
                    replace = True
                elif before is None:
                    before = front
            elif kind == "set_reminder" and action.get("text"):
                at, day, repeat = (str(action[k]) if action.get(k) else None for k in ("at", "day", "repeat"))   # an AI may send numbers
                result = reminders.add(str(action["text"]), action.get("minutes"), at, repeat, day)
                if action.get("snooze") and not result.startswith("Sorry"):
                    reminders.mark_snoozed(action["text"])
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
                elif action.get("enter"):
                    notes.append("I typed it. Press Enter yourself: I leave sending to you.")
                replace = True
            elif kind == "voice":
                notes.append(change_voice(action))
                replace = True
            elif kind == "routine_timer":
                name = str(action.get("name"))
                notes.append(reminders.stop_routine(name) if action.get("do") == "stop"
                             else reminders.add_routine(name, str(action.get("at")), str(action.get("repeat") or "")))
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
                    for one in str(action.get("kind") or "reminder").split(" and "):       # "my alarms and timers"
                        notes.append(reminders.cancel(one, str(action.get("what") or "")))
                elif action.get("do") == "move":
                    notes.append(reminders.move(str(action.get("kind") or "alarm"), str(action.get("what") or ""), str(action.get("at") or ""),
                                                action.get("day"), float(action.get("minutes") or 0)))
                elif action.get("do") == "left":
                    notes.append(reminders.time_left(str(action.get("what") or "")))
                elif action.get("do") == "when":
                    notes.append(when_question(action))
                else:
                    listed = reminders.describe()
                    notes.append("You have no reminders." if listed == "none" else IN_USE if listed.startswith("not known") else f"Your reminders: {listed}.")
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
                elif key == "mute":             # the key alone would switch the sound on again
                    import laptop
                    notes.append(laptop.mute())
                elif key in media.KEYS:
                    media.media_key(key, times=5 if key.startswith("volume") else 1)
                    notes.append({"next": "Next song.", "previous": "Previous song.", "volume_up": "Louder.",
                                  "volume_down": "Quieter.", "mute": "Muted."}.get(key, "Done."))
                replace = sleep = True
            elif kind == "remember":
                import memory
                if not memory.add_fact(str(action.get("fact", ""))) and memory.full():
                    notes.append(memory.FULL)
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
                    import phone_files
                    if not action.get("phone"):
                        notes.append(pc.screenshot())
                    else:                             # asked for from the phone: only into the chat, nothing is saved on the laptop
                        hook = UI_HOOKS.get("phone_file")
                        notes.append(phone_files.SECRETS_OPEN if phone_files.secrets_on_screen() else hook("screenshot", "", True) if hook
                                     else "The Telegram bot only works with my window open.")
                        replace = True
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
                elif do == "volume_change":
                    notes.append(laptop.change_volume(max(-100, min(100, int(value)))))
                elif do in ("mute", "unmute"):
                    notes.append(laptop.mute(do == "mute"))
                else:                                    # the AI made something up, like "turn off"
                    notes.append("I can't do that one yet.")
                replace = True
            elif kind == "google_search" and action.get("query"):
                notes.append(media.google(str(action["query"])))
                replace = True
            elif kind == "youtube_search" and action.get("query"):
                notes.append(media.youtube(str(action["query"])))
                replace = True
            elif kind == "guard":
                hook = UI_HOOKS.get("guard")
                notes.append(hook(action) if hook else "The guard only works with my window open.")
                replace = True
            elif kind == "alerts":
                hook = UI_HOOKS.get("alerts")
                notes.append(hook(action) if hook else "The alerts only work with my window open.")
                replace = True
            elif kind == "night_report":
                hook = UI_HOOKS.get("night_report")
                notes.append(hook(action) if hook else "The morning report only works with my window open.")
                replace = True
            elif kind == "clear_reminders":
                notes.append(reminders.clear())
            elif kind == "telegram" and str(action.get("do")).startswith("contact_"):
                hook = UI_HOOKS.get("contact")
                notes.append(hook(dict(action)) if hook else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "telegram" and action.get("do") in ("send_file", "screenshot", "files_on", "files_off", "control_on", "control_off", "photo", "video", "sound"):
                hook = UI_HOOKS.get("phone_file")
                notes.append(hook(str(action["do"]), str(action.get("query") or ""), action.get("phone") is True) if hook
                             else "The Telegram bot only works with my window open.")
                replace = True
            elif kind == "telegram" and action.get("do") == "message":
                hook = UI_HOOKS.get("phone_message")
                notes.append(hook(str(action.get("say") or ""), action.get("private") is True) if hook else "The Telegram bot only works with my window open.")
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
        except media.Blocked as reason:                  # your own rule, not a fault
            notes.append(str(reason))
            replace = True
        except Exception as error:
            log.exception("The action %r failed: %s", kind, error)
            notes.append("Sorry, that didn't work.")
        finally:
            if store.held():                             # "your list is empty" or "it didn't work" would not be the truth
                if kind != "briefing":
                    del notes[already:]
                notes.append(store.held())
                replace = True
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
