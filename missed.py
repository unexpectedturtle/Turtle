"""
missed.py - "what did I miss?": the alarms and reminders that already went off.

Kept in data/history.json on the laptop (the last 50, for one week). "Forget everything about me" clears it too.
"""

import datetime as dt
import re
import threading
import time

import config
import store

KEEP, DAYS = 50, 7


_lock = threading.Lock()          # the laptop and the Telegram bot can save at the same moment


def _file():
    return config.DATA_DIR / "history.json"


def load() -> list:
    since = time.time() - DAYS * 86400
    return [i for i in store.read_json(_file(), list)
            if isinstance(i, dict) and isinstance(i.get("text"), str) and isinstance(i.get("at"), (int, float)) and since < i["at"] < 4e9]


def note(text: str, unanswered=False):
    """A reminder just went off. unanswered: an alarm that rang until it gave up."""
    with _lock:
        store.try_write_json(_file(), (load() + [{"text": text[:200], "at": time.time(), "unanswered": bool(unanswered)}])[-KEEP:])


def clear():
    with _lock:
        for path in (_file(), *store.copies(_file())):
            try:
                path.unlink(missing_ok=True)
            except OSError:                      # held open by something: empty it instead
                store.write_json(_file(), [])


def describe() -> str:
    items = [i for i in load() if -60 < time.time() - i["at"] < 86400]          # not from the future: the clock was set back
    if not items:
        return "No alarms or reminders went off in the last day."
    said = [f"{dt.datetime.fromtimestamp(i['at']).strftime('%I:%M %p').lstrip('0')}, {i['text'].rstrip('.!')}"
            + (" (you didn't answer)" if i.get("unanswered") else "") for i in items[-8:]]
    return "In the last day: " + "; ".join(said) + "."


def parse(t: str):
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", t.strip(" .!?"))
    if re.fullmatch(r"(?:what|anything|did i miss anything|have i missed anything)(?: (?:did|have) i miss(?:ed)?)?(?: today| while i was (?:away|gone|out|asleep))?"
                    r"|(?:what|which) (?:alarms|reminders) (?:went off|did i miss|have i missed)(?: today)?", t) and "miss" in t + " " or \
            re.fullmatch(r"(?:what|which) (?:alarms|reminders) went off(?: today)?", t):
        return {"type": "missed"}
    return None
