"""
tools.py - the things Turtle can actually DO.

  * time and date
  * web search (DuckDuckGo: free, no key)
  * open apps and websites
  * reminders (saved in data/reminders.json, so they survive a restart)

The brain decides which tool to use; this file just does the work.

Test every tool once:   python tools.py
"""

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import threading
import time
import webbrowser

import config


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
def _launch(target: str):
    """Start a program, a shell: link or a URL the way the Run box (Win+R) would."""
    if target.startswith(("http://", "https://")):
        webbrowser.open(target)
    elif re.match(r"^[a-z][a-z0-9+.-]*:", target) and not re.match(r"^[a-zA-Z]:\\", target):
        os.startfile(target)                               # notion:, ms-settings:, shell:...
    elif shutil.which(target):
        subprocess.Popen([shutil.which(target)], creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        os.startfile(target)                               # let Windows figure it out


def open_app(name: str) -> str:
    """Open an app by its everyday name. Returns a short result for Turtle to say."""
    key = name.lower().strip().removesuffix(" app")
    target = config.APPS.get(key)
    if target is None:
        # Try the name itself: "open paint" -> mspaint might not work, "open spotify" might.
        target = key.replace(" ", "")
    try:
        _launch(target)
        return f"Opened {name}."
    except OSError:
        return f"Sorry, I couldn't find an app called {name}."


def open_website(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opened {url}."


# ------------------------------------------------------------------ reminders
class Reminders:
    """A small to-remind list saved as JSON. Thread-safe."""

    def __init__(self, path=config.REMINDERS_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.items = json.loads(path.read_text("utf-8")) if path.exists() else []

    def _save(self):
        self.path.write_text(json.dumps(self.items, indent=2), "utf-8")

    def add(self, text: str, minutes: float = None, at: str = None) -> str:
        """Add a reminder `minutes` from now, or at a clock time like '15:30' or '3:30 PM'."""
        when = None
        if at:
            when = _parse_clock_time(at)
        if when is None and minutes is not None:
            when = dt.datetime.now() + dt.timedelta(minutes=float(minutes))
        if when is None:
            return "Sorry, I didn't catch when to remind you."
        with self.lock:
            self.items.append({"text": text, "due": when.timestamp()})
            self.items.sort(key=lambda r: r["due"])
            self._save()
        return f"Okay, I'll remind you at {when.strftime('%I:%M %p').lstrip('0')}."

    def pop_due(self):
        """Remove and return reminders whose time has come."""
        with self.lock:
            due = [r for r in self.items if r["due"] <= time.time()]
            if due:
                self.items = [r for r in self.items if r["due"] > time.time()]
                self._save()
        return due

    def describe(self) -> str:
        """Upcoming reminders as text (the brain sees this so it can answer questions)."""
        with self.lock:
            if not self.items:
                return "none"
            return "; ".join(
                f"{dt.datetime.fromtimestamp(r['due']).strftime('%a %I:%M %p')}: {r['text']}"
                for r in self.items)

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
def quick_reply(text: str):
    """
    Answer the simplest requests instantly, without asking the AI (saves a few seconds).
    Returns (spoken_reply, actions) or None if the brain should handle it.
    """
    t = re.sub(r"[,.!?]", "", text.lower()).strip()
    t = re.sub(r"^(hey )?turtle ", "", t)
    if re.fullmatch(r"(what('s| is) the )?time( is it)?( now)?|what time is it( now)?", t):
        return f"It's {dt.datetime.now().strftime('%I:%M %p').lstrip('0')}.", []
    if re.fullmatch(r"(what('s| is) )?(today'?s |the )?date( today)?|what day is (it|today)( today)?", t):
        return f"Today is {now_text().rsplit(',', 1)[0]}.", []
    m = re.fullmatch(r"(?:please )?(?:open|launch|start) (?:the |my )?(.+?)(?: app)?(?: please)?", t)
    if m and m.group(1) in config.APPS:
        return f"Opening {m.group(1)}.", [{"type": "open_app", "name": m.group(1)}]
    if re.fullmatch(r"(that's all|never ?mind|go to sleep|stop|goodbye|bye|thanks?|thank you)( turtle)?", t):
        return "Okay.", [{"type": "sleep"}]
    # "Turn off", "shut up", "be quiet", "stop listening"... anywhere in a short sentence = go to sleep.
    if len(t.split()) <= 8 and re.search(
            r"\b(turn (it )?off|shut up|be quiet|go away|stop (it|talking|listening)|leave me alone|"
            r"go to sleep|not talking to you|i'?m not talking to you)\b", t):
        return "Okay.", [{"type": "sleep"}]
    reminder = parse_reminder(t)
    if reminder:
        return "", [reminder]
    return None


NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
                "forty-five": 45, "sixty": 60}
CLOCK = r"(\d{1,2}(?::\d{2})?\s*(?:am|pm|a m|p m)?|noon|midnight)"


def parse_reminder(t: str):
    """
    Understand reminders and alarms exactly, without the AI (small AIs are bad at clock maths):
      "remind me to stretch in 20 minutes", "set an alarm for 9 am",
      "wake me up at 7:30", "remind me at 3 pm to call mom", "set a timer for 5 minutes"
    Returns a set_reminder action, or None.
    """
    if not re.search(r"\b(remind|alarm|timer|wake me)\b", t):
        return None
    what = None
    m = re.search(r"\bto (?!\d)(.+?)(?= in \S+ (?:minute|min|hour|second)| at \d| for \d|$)", t)
    if m:
        what = m.group(1).strip()
    # "in 20 minutes" / "for 5 minutes" / "in an hour" / "in half an hour"
    if "half an hour" in t:
        return {"type": "set_reminder", "text": what or "Your reminder", "minutes": 30}
    m = re.search(r"\b(?:in|for) (\d+(?:\.\d+)?|[a-z-]+) (minutes?|mins?|hours?|hrs?|seconds?|secs?)\b", t)
    if m:
        amount = float(m.group(1)) if m.group(1)[0].isdigit() else NUMBER_WORDS.get(m.group(1))
        if amount:
            unit = m.group(2)
            minutes = amount * 60 if unit.startswith(("hour", "hr")) else amount / 60 if unit.startswith("sec") else amount
            label = what or ("Your timer is done" if "timer" in t else "Your reminder")
            return {"type": "set_reminder", "text": label, "minutes": minutes}
    # "at 9 am" / "for 7:30" / "at noon"
    m = re.search(rf"\b(?:at|for) {CLOCK}(?!\s*(?:minute|min|hour|second))", t)
    if m:
        clock = m.group(1).replace("a m", "am").replace("p m", "pm")
        clock = {"noon": "12:00 pm", "midnight": "12:00 am"}.get(clock, clock)
        if _parse_clock_time(clock):
            label = what or ("Wake up! It's your alarm" if re.search(r"alarm|wake me", t) else "Your reminder")
            return {"type": "set_reminder", "text": label, "at": clock}
    return None


# ------------------------------------------------------------------ run what the brain asked for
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
            elif kind == "open_website" and action.get("url"):
                open_website(str(action["url"]))
            elif kind == "set_reminder" and action.get("text"):
                notes.append(reminders.add(str(action["text"]), action.get("minutes"), action.get("at")))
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
