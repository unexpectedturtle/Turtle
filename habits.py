"""
habits.py - "what do I usually do in the morning?"

Turtle counts what you ask for (which app, music, a mode, a focus timer) and at what time of day: only
the kind and the name, never your words. It stays in data/habits.json. "Forget everything about me" clears it.
"""

import datetime as dt
import re
import threading
import time

import config
import store

KEEP, DAYS = 1000, 60
PARTS = ((5, "morning"), (12, "afternoon"), (18, "evening"), (23, "night"))


_lock = threading.Lock()          # the laptop and the Telegram bot can save at the same moment


def _file():
    return config.DATA_DIR / "habits.json"


def load() -> list:
    since = time.time() - DAYS * 86400
    return [i for i in store.read_json(_file(), list)
            if isinstance(i, dict) and isinstance(i.get("what"), str) and isinstance(i.get("at"), (int, float)) and since < i["at"] < 4e9]


def describe_action(action):
    """A few words for one thing you asked for, or None if it isn't a habit."""
    kind, name = action.get("type"), " ".join(str(action.get("name") or "").split()).lower()[:40]
    if kind == "open_app" and name:
        return f"open {name}"
    if kind == "routine" and name:
        return f"start {name} mode"
    return {"play_music": "play music", "pomodoro": "start a pomodoro", "focus": "start a focus timer",
            "briefing": "ask for your briefing", "news": "check the news"}.get(kind)


def note(actions):
    found = [w for w in (describe_action(a) for a in actions if isinstance(a, dict)) if w]
    if found:
        with _lock:
            store.try_write_json(_file(), (load() + [{"what": w, "at": time.time()} for w in found])[-KEEP:])


def part_of(hour: int) -> str:
    return next((name for start, name in reversed(PARTS) if hour >= start), "night")


def describe(part="") -> str:
    days = {}                       # what -> the different days it happened
    for item in load():
        when = dt.datetime.fromtimestamp(item["at"])
        if not part or part_of(when.hour) == part:
            days.setdefault(item["what"], set()).add(when.date())
    often = sorted((w for w in days if len(days[w]) >= 3), key=lambda w: -len(days[w]))[:4]
    when = f"in the {part}" if part and part != "night" else "at night" if part else "most days"
    if not often:
        return f"I haven't noticed a habit {when} yet. Something has to happen on three different days."
    return f"What you usually do {when}: " + "; ".join(f"{w}, {len(days[w])} days" for w in often) + "."


def clear():
    with _lock:
        for path in (_file(), _file().with_suffix(".bad")):
            try:
                path.unlink(missing_ok=True)
            except OSError:                      # held open by something: empty it instead
                store.write_json(_file(), [])


def parse(t: str):
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", t.strip(" .!?"))
    m = re.fullmatch(r"what (?:do i (?:usually|normally|often) do|are my habits)(?: (?:in the|at) (morning|afternoon|evening|night))?", t)
    return {"type": "habits", "part": m.group(1) or ""} if m else None
