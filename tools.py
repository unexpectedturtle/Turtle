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
import os
import re
import subprocess
import threading
import time

import config
import media
import pc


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
class Reminders:
    """A small to-remind list saved as JSON. Thread-safe."""

    def __init__(self, path=config.REMINDERS_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.items = json.loads(path.read_text("utf-8")) if path.exists() else []

    def _save(self):
        self.path.write_text(json.dumps(self.items, indent=2), "utf-8")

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
                if day == "tomorrow":
                    when = dt.datetime.combine(today + dt.timedelta(days=1), when.time())
                elif str(day).split()[-1] in WEEKDAYS:
                    ahead = (WEEKDAYS.index(day.split()[-1]) - today.weekday()) % 7
                    if ahead == 0 and (day.startswith("next") or
                                       dt.datetime.combine(today, when.time()) <= dt.datetime.now()):
                        ahead = 7
                    when = dt.datetime.combine(today + dt.timedelta(days=ahead), when.time())
        if when is None and minutes is not None:
            when = dt.datetime.now() + dt.timedelta(minutes=float(minutes))
        if when is None:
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
            due = [r for r in self.items if r["due"] <= time.time()]
            if due:
                self.items = [r for r in self.items if r["due"] > time.time()]
                for item in due:
                    if item.get("repeat") == "daily":            # ring again tomorrow
                        when = dt.datetime.fromtimestamp(item["due"])
                        while when.timestamp() <= time.time():
                            when += dt.timedelta(days=1)
                        self.items.append({**item, "due": when.timestamp()})
                self.items.sort(key=lambda r: r["due"])
                self._save()
        return due

    def describe(self) -> str:
        """Upcoming reminders as text (the brain sees this so it can answer questions)."""
        with self.lock:
            if not self.items:
                return "none"
            return "; ".join(
                f"{dt.datetime.fromtimestamp(r['due']).strftime('%a %I:%M %p')}: {r['text']}"
                + (" (every day)" if r.get("repeat") == "daily" else "")
                for r in self.items)

    def cancel(self, kind: str = "reminder", what: str = "") -> str:
        """Cancel one reminder (by its words or time), or all of them."""
        words = what.lower().split()
        everything = "all" in words or "every" in words or (kind == "reminders" and not words)
        words = [w for w in words if w not in ("all", "every", "of", "my", "the", "a", "an", "to", "for", "at", "that")]
        clock = _parse_clock_time(" ".join(words)) if words else None
        with self.lock:
            matches = list(self.items)
            if kind.startswith("alarm"):
                matches = [r for r in matches if "alarm" in r["text"].lower() or "wake" in r["text"].lower()]
            elif kind.startswith("timer"):
                matches = [r for r in matches if "timer" in r["text"].lower()]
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

    def clear(self) -> str:
        with self.lock:
            self.items = []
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
    m = re.fullmatch(r"(?:please )?remember (?:that )?(.{3,200})", t)
    if m and not re.match(r"(?:to|me to) ", m.group(1)):        # "remind me to..." style goes to reminders
        swap = {"i": "you", "i'm": "you're", "am": "are", "my": "your", "me": "you", "mine": "yours", "myself": "yourself"}
        fact = " ".join(swap.get(word, word) for word in m.group(1).split())
        memory.add_fact(fact[:1].upper() + fact[1:])                  # "I study IT" -> "You study IT"
        return "Okay, I'll remember that.", []
    if re.fullmatch(r"what do you (know|remember) about me|what do you remember", t):
        data = memory.load()
        if not data["name"] and not data["facts"]:
            return "I don't know anything about you yet.", []
        parts = ([f"Your name is {data['name']}."] if data["name"] else []) + data["facts"][-5:]
        return " ".join(p if p.endswith(".") else p + "." for p in parts), []
    if re.fullmatch(r"forget (everything|all)( about me)?|forget my name|delete (my|your) memory", t):
        memory.forget_all()
        hook = UI_HOOKS.get("name")
        if hook:
            hook("")
        return "Okay, I've forgotten everything about you.", []
    return None


def fix_misheard(text: str) -> str:
    """Speech recognition often writes "Notion" as "motion". Put it back, but only where an app or
    widget is meant, so "the laws of motion" stays as it is."""
    text = re.sub(r"\b(open|launch|start|close|show( me)?|go to)( the| my| a)? motion\b", r"\1\3 notion", text,
                  flags=re.IGNORECASE)
    return re.sub(r"\bmotion(?= (app|widget|page|shortcuts?)\b)", "notion", text, flags=re.IGNORECASE)


def quick_reply(text: str):
    """
    Answer the simplest requests instantly, without asking the AI (saves a few seconds).
    Returns (spoken_reply, actions) or None if the brain should handle it.
    """
    t = re.sub(r"[,!?]|\.(?!\w)", "", text.lower()).strip()   # keep dots inside "github.com"
    t = re.sub(r"^(hey )?turtle ", "", t)
    t = fix_misheard(t)
    daily = parse_daily(t)
    if daily:
        return "", [daily]
    remembered = memory_reply(t)
    if remembered is not None:
        return remembered
    if re.fullmatch(r"(what('s| is) the )?time( is it)?( now)?|what time is it( now)?", t):
        return f"It's {dt.datetime.now().strftime('%I:%M %p').lstrip('0')}.", []
    if re.fullmatch(r"(what('s| is) )?(today'?s |the )?date( today)?|what day is (it|today)( today)?", t):
        return f"Today is {now_text().rsplit(',', 1)[0]}.", []
    m = re.fullmatch(r"(?:please )?(?:open|launch|start) (?:the |my )?(.+?)(?: app)?(?: please)?", t)
    if m and m.group(1) not in media.SITES and _installed(m.group(1)):
        return f"Opening {m.group(1)}.", [{"type": "open_app", "name": m.group(1)}]
    if re.fullmatch(r"(that's all|never ?mind|go to sleep|stop|goodbye|bye|thanks?|thank you)( turtle)?", t):
        return "Okay.", [{"type": "sleep"}]
    # Laptop and music commands come first, so "turn off the keyboard light" isn't "turn off" = sleep.
    early = parse_laptop(t) or parse_music_or_web(t)
    if early and early["type"] in ("laptop", "media"):
        return "", [early]
    # "Turn off", "shut up", "be quiet", "stop listening"... anywhere in a short sentence = go to sleep.
    about_it = re.match(r"(what|how|why|when|where|who|does|do|is|are)\b", t) or \
        re.search(r"\bmean(s|ing)?\b|\b(don't|do not) (want (to|you to) )?(go|turn|stop|be|shut)\b", t)
    if len(t.split()) <= 8 and not about_it and re.search(
            r"\b(turn (it )?off|shut up|be quiet|go away|stop (it|talking|listening)|leave me alone|"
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
    if re.search(r"\b(turtle'?s? settings|settings (of|for) turtle|(your|the) (turtle )?settings|settings page|"
                 r"change (your|turtle'?s?) settings)\b", t) and not re.search(r"\b(windows|system|display|sound)\b", t):
        return {"type": "laptop", "do": "settings", "value": 0}
    # --- desktop widgets: "make me a Claude widget", "close all widgets"
    m = re.search(r"\b(claude|cloud|clod|notion|clock|time|system|stats|usage|music|spotify|all|the)?\s*widgets?\b", t)
    if m:
        kind = {"cloud": "claude", "clod": "claude", "time": "clock", "stats": "system", "usage": "system",
                "spotify": "music", "the": None}.get(m.group(1), m.group(1))
        if re.search(r"\b(close|remove|delete|hide|get rid of)\b", t):
            return {"type": "widget", "kind": kind or "all", "show": False}
        if kind and kind != "all":
            return {"type": "widget", "kind": kind, "show": True}
    # --- the dashboard (laptop usage screen)
    if re.search(r"\b(close|hide)\b.*\b(dashboard|monitor|stats|usage)\b", t):
        return {"type": "dashboard", "show": False}
    numbers = r"(usage|stats|statistics|percentages?)"
    if re.search(rf"\b(dashboard|system (monitor|status|stats)|how('s| is) my (laptop|computer|pc) doing|"
                 rf"(cpu|gpu|ram|memory|processor) (usage|load|percentages?)|how much (ram|memory|cpu)|"
                 rf"(laptop|computer|pc|system) {numbers}|{numbers} (of|on|for) (my |the )?(laptop|computer|pc))\b", t) \
            or re.fullmatch(rf"((show|open)( me)? )?(the |my )?{numbers}|what('s| is| does) the usage", t):
        return {"type": "dashboard", "show": True}
    # --- performance modes (ASUS Armoury Crate modes)
    # Only "... mode" / "... profile", or a clear order ending in the mode's name. Never a question.
    modes = r"(turbo|game|gaming|silent|quiet|performance|balanced)"
    ask = r"(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you |i want |give me )?"
    m = (re.fullmatch(rf"{ask}(?:(?:switch|set|put|turn on|activate|enable|go|change|use)\b.*?)??(?: ?the )? ?"
                      rf"{modes} (?:mode|profile)(?: on)?", t)
         or re.search(rf"\b(?:switch|set|put|go)(?: (?:my |the )?(?:laptop|computer|pc|it))?(?: (?:to|into|in|on))?"
                      rf"(?: the)? {modes}$", t))
    if m and "keyboard" not in t and not re.match(r"(is|are|am|was|what|what's|why|how|does|do|did)\b", t):
        return {"type": "laptop", "do": "mode", "value": m.group(1)}
    # --- keyboard lights (ASUS Aura): colour, effects, brightness
    if re.search(r"\bkeyboard\b|\bbacklight\b|\brgb\b", t) and re.search(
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
    if re.fullmatch(r"(pause|stop|turn off|mute)( the| my)? (music|song|spotify|video)|pause( it)?", t):
        return {"type": "media", "key": "play_pause_off"}
    if re.fullmatch(r"(resume|continue|unpause)( the| my)?( music| song| spotify)?", t):
        return {"type": "play_music", "query": ""}
    if re.fullmatch(r"(next|skip)( this)?( song| track| one)?|play the next (song|track|one)", t):
        return {"type": "media", "key": "next"}
    if re.fullmatch(r"(previous|last|go back( to the)?( previous)?)( song| track)", t):
        return {"type": "media", "key": "previous"}
    if re.fullmatch(r"(turn (it |the volume |the music )?up|(volume|sound) up|louder|make it louder)", t):
        return {"type": "media", "key": "volume_up"}
    if re.fullmatch(r"(turn (it |the volume |the music )?down|(volume|sound) down|quieter|make it quieter)", t):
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
            and not re.search(r"\bwith me\b|^(?:a )?(?:game|games|chess)\b", m.group(1)):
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
                "forty-five": 45, "sixty": 60}
CLOCK = r"(\d{1,2}(?::\d{2})?\s*(?:am|pm|a m|p m)?|noon|midnight)"


def parse_daily(t: str):
    """Routines ("work mode"), the morning briefing, the weather and your city."""
    import routines
    t = re.sub(r"\b(please|for me)\b", "", t)
    t = re.sub(r"^(?:(?:hey|okay|ok|so|now) )?(?:(?:can|could) you )?", "", re.sub(r"\s+", " ", t).strip()).strip()
    m = re.fullmatch(r"(?:(?:start|activate|turn on|switch to|go to) )?(?:my |the )?([a-z]+) mode", t)
    if m and m.group(1) in routines.load():
        return {"type": "routine", "name": m.group(1)}
    if re.fullmatch(r"good morning( turtle)?|brief me|((give|tell) me )?(my |the )?(morning |daily )?briefing", t):
        return {"type": "briefing"}
    m = re.fullmatch(r"(?:my city is|set my city to) ([^\W\d_](?:[^\W\d_]|[ .'-]){1,50})", t)
    if m:
        return {"type": "city", "name": m.group(1).strip().title()}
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
    if re.fullmatch(r"lock( down)?( my| the)? (laptop|computer|pc|screen)|lock it", t):
        return {"type": "laptop", "do": "lock"}
    if re.fullmatch(r"(take|capture|grab)( me)?( a| the)? (screenshot|screen shot|picture of (my|the) screen)|screenshot", t):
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
    t = re.sub(r"\b(at|for) (\d{1,2}) ([0-5]\d)\b(?! ?" + UNIT + ")", r"\1 \2:\3", t)
    t = re.sub(r"\b(\d+|" + "|".join(HOURS) + rf") and a half ({UNIT})",
               lambda m: f"{(HOURS.get(m.group(1)) or int(m.group(1))) + 0.5} {m.group(2)}", t)
    return t


def parse_reminder_control(t: str):
    """"What are my reminders", "cancel my alarm", "cancel the stretch reminder"."""
    if re.fullmatch(r"(what are|what's|list|read|show( me)?|tell me)( all)?( of)?( my| the)? (reminders|alarms|timers)|"
                    r"(do i have|have i got) (any )?(reminders|alarms|timers)( set)?", t):
        return {"type": "reminders", "do": "list"}
    m = re.fullmatch(r"(?:please |can you |could you )?(?:cancel|delete|remove|clear|stop)(?: (.*?))?"
                     r" ?\b(reminders?|alarms?|timers?)\b(?: (.*))?", t)
    if m:
        what = " ".join(part for part in (m.group(1), m.group(3)) if part)
        return {"type": "reminders", "do": "cancel", "kind": m.group(2), "what": what}
    return None


def parse_reminder(t: str):
    """
    Understand reminders and alarms exactly, without the AI (small AIs are bad at clock maths):
      "remind me to stretch in 20 minutes", "set an alarm for 9 am",
      "wake me up at 7:30", "remind me at 3 pm to call mom", "set a timer for 5 minutes"
    Returns a set_reminder action, or None.
    """
    if not re.search(r"\b(remind|alarm|timer|wake me)\b", t):
        return None
    daily = r"\b(every ?day|daily|every (morning|night|evening))\b"
    repeat = "daily" if re.search(daily, t) else None
    named = re.search(rf"\b(?:(next) |on |this )?({'|'.join(WEEKDAYS)})\b", t)
    day = "tomorrow" if re.search(r"\btomorrow\b", t) else None
    if named and not repeat:
        day = ("next " if named.group(1) else "") + named.group(2)
        t = t.replace(named.group(0), "")
    t = _plain_times(t)
    late = re.search(r"\b(tonight|night|evening)\b", t)
    # Take the day words out, so they don't end up inside the reminder's text.
    t = re.sub(rf"{daily}|\b(tomorrow( (morning|evening|night))?|tonight|today)\b", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    what = None
    m = re.search(r"\bto (?!\d)(.+?)(?= in \S+ (?:minute|min|hour|second)| at \d| for \d|$)", t)
    if m:
        what = m.group(1).strip()
    # "in 20 minutes" / "for 5 minutes" / "in an hour" / "in half an hour"
    if "half an hour" in t:
        return {"type": "set_reminder", "text": what or "Your reminder", "minutes": 30}
    number = r"(?:\d+(?:\.\d+)?|[a-z-]+)"
    m = re.search(rf"\b(?:in|for) ({number} {UNIT}(?: (?:and )?{number} {UNIT})*)\b", t)
    if m:
        minutes = 0
        for amount, unit in re.findall(rf"({number}) ({UNIT})", m.group(1).replace(" and ", " ")):
            amount = float(amount) if amount[0].isdigit() else NUMBER_WORDS.get(amount, 0)
            minutes += amount * 60 if unit.startswith(("hour", "hr")) else amount / 60 if unit.startswith("sec") else amount
        if minutes:
            label = what or ("Your timer is done" if "timer" in t else "Your reminder")
            return {"type": "set_reminder", "text": label, "minutes": minutes, "timer": "timer" in t}
    # "at 9 am" / "for 7:30" / "at noon"
    m = re.search(rf"\b(?:at|for|to|on|alarm) {CLOCK}(?!\s*(?:minute|min|hour|second))", t)
    if m:
        clock = m.group(1).replace("a m", "am").replace("p m", "pm").strip()
        clock = {"noon": "12:00 pm", "midnight": "12:00 am"}.get(clock, clock)
        if late and not re.search(r"[ap]m", clock) and re.match(r"([1-9]|1[01])(:\d\d)?$", clock):
            clock += " pm"                       # "tonight at 9" means 9 in the evening
        if _parse_clock_time(clock):
            label = what or ("Wake up! It's your alarm" if re.search(r"alarm|wake me", t) else "Your reminder")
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
                result = reminders.add(str(action["text"]), action.get("minutes"), action.get("at"),
                                       action.get("repeat"), action.get("day"))
                if action.get("timer") and action.get("minutes") and not result.startswith("Sorry"):
                    result = f"Timer set for {_say_duration(float(action['minutes']))}."
                notes.append(result)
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
            elif kind == "close_app" and action.get("name"):
                notes.append(pc.close_app(str(action["name"])))
                replace = True
            elif kind == "mascot":
                hook = UI_HOOKS.get("mascot")
                if hook:
                    hook(bool(action.get("show", True)))
                notes.append("Here I am!" if action.get("show", True) else "Okay, hiding.")
                replace = True
            elif kind == "reminders":
                if action.get("do") == "cancel":
                    notes.append(reminders.cancel(str(action.get("kind") or "reminder"), str(action.get("what") or "")))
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
                notes.append(f"Here's your {what} widget." if action.get("show", True) else "Widgets closed.")
                replace = True
            elif kind == "dashboard":
                hook = UI_HOOKS.get("dashboard")
                if hook:
                    hook(bool(action.get("show", True)))
                if action.get("show", True):
                    import sysstats
                    stats = sysstats.SystemStats()
                    stats.refresh()
                    time.sleep(0.6)
                    stats.refresh()
                    notes.append(sysstats.summary_sentence(stats.snapshot()[0]))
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
                    notes.append(laptop.set_brightness(int(value)))
                elif do == "brightness_change":
                    notes.append(laptop.change_brightness(int(value)))
                elif do == "volume":
                    notes.append(laptop.set_volume(int(value)))
                elif do == "mute":
                    notes.append(laptop.mute())
                replace = True
            elif kind == "google_search" and action.get("query"):
                notes.append(media.google(str(action["query"])))
                replace = True
            elif kind == "youtube_search" and action.get("query"):
                notes.append(media.youtube(str(action["query"])))
                replace = True
            elif kind == "clear_reminders":
                notes.append(reminders.clear())
            elif kind == "sleep":
                sleep = True
        except Exception as error:
            notes.append(f"Sorry, that didn't work: {error}")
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
