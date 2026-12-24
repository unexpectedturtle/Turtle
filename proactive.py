"""
proactive.py - Turtle speaks up first: a task that has been waiting for days.

(Meetings are warned about 15 minutes early by agenda.py.) At most one nudge a day, only between 9 in the
morning and 9 in the evening, and it is a silent pop-up, never a voice. "Stop nudging me" switches it off.
"""

import datetime as dt
import re
import time

import config
import store
import todo

OLD_DAYS = 3


def _file():
    return config.DATA_DIR / "proactive.json"


def _state() -> dict:
    return store.read_json(_file(), dict)


def switch(on: bool) -> str:
    store.write_json(_file(), {**_state(), "off": not on})
    return "Okay. I'll tell you when a task has been waiting a while." if on else "Okay. No more nudges."


def nudge(now=None):
    """The words of today's nudge, or None."""
    now = now or dt.datetime.now()
    state = _state()
    if state.get("off") or not 9 <= now.hour < 21 or state.get("day") == now.date().isoformat():
        return None
    limit = now.timestamp() - OLD_DAYS * 86400
    todo.date_undated(now.timestamp())         # tasks from before dates were kept start counting today
    waiting = [t for t in todo.tasks() if not t["done"] and t.get("added", time.time()) < limit]
    if not waiting:
        return None
    if not store.try_write_json(_file(), {**state, "day": now.date().isoformat()}):
        return None                                 # it would come again every ten seconds
    oldest = min(waiting, key=lambda t: t["added"])
    days = int((now.timestamp() - oldest["added"]) // 86400)
    more = f" And {len(waiting) - 1} more {'is' if len(waiting) == 2 else 'are'} waiting." if len(waiting) > 1 else ""
    return f"{oldest['text']} has been on your list for {days} days.{more}"


def parse(t: str):
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", t.strip(" .!?"))
    if re.fullmatch(r"stop (?:nudging|warning) me(?: about (?:my )?(?:old )?tasks)?", t):
        return {"type": "nudges", "on": False}
    if re.fullmatch(r"(?:nudge me again|(?:start|keep) nudging me|(?:warn|tell) me about old tasks)", t):
        return {"type": "nudges", "on": True}
    return None
