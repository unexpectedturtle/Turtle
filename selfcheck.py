"""
selfcheck.py - "Turtle, check yourself": the microphone, Telegram, the internet, the disk and recent errors.
Read only: it changes nothing and sends nothing.
"""

import re
import shutil

import config


UNREAD = "unreadable"


def errors(lines: int = 2000):
    """(how many errors the log has since Turtle started, the last one, cut short)."""
    try:
        text = (config.DATA_DIR / "turtle.log").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return 0, ""
    except OSError:
        return 1, UNREAD
    text = re.split(r"(?m)^\S+ INFO +\S+: Turtle starts\. It is ", text)[-1]            # older ones may be weeks old: the log only has the time
    found = [line for line in text.splitlines()[-lines:] if re.search(r"^\S+(?: \S+)? (?:ERROR|CRITICAL)\b", line)]
    last = found[-1] if found else ""
    last = re.sub(r"\d{5,15}:[A-Za-z0-9_-]{30,60}", "<token>", re.sub(r"[A-Za-z]:\\.*", "<a file>", last))
    return len(found), last.split(": ", 1)[-1][:120]


def report(facts: dict) -> str:
    """facts: {"mic": True/False/None, "telegram": "on"/"off"/"trouble"/None, "online": bool}"""
    good, bad = [], []
    mic, telegram = facts.get("mic"), facts.get("telegram")
    if mic is not None:
        (good if mic else bad).append("the microphone is hearing" if mic else "I'm getting no sound from the microphone")
    if telegram == "on":
        good.append("Telegram is connected")
    elif telegram:
        bad.append("the Telegram bot is off" if telegram == "off" else "Telegram isn't answering")
    if "online" in facts:
        (good if facts["online"] else bad).append("the internet works" if facts["online"] else "there's no internet")
    try:
        free = shutil.disk_usage(config.DATA_DIR).free / 1e9
        (bad if free < 5 else good).append(f"{free:.0f} gigabytes are free on the disk")
    except OSError:
        pass
    count, last = errors()
    if count:
        bad.append("I can't read my own log" if last == UNREAD else f"the log has {count} recent error{'s' * (count != 1)}, the last one: {last}")
    else:
        good.append("there are no recent errors")
    head = "Something needs attention: " + "; ".join(bad) + ". " if bad else "Everything looks fine. "
    return head + ("Working: " + ", ".join(good) + "." if good else "")


def parse(t: str):
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", t.strip(" .!?"))
    if re.fullmatch(r"(?:check|test|diagnose) (?:yourself|your ?self)|run (?:a )?self[ -]?(?:check|test)|are you (?:working|healthy)(?: properly| ok| okay)?", t):
        return {"type": "selfcheck"}
    return None
