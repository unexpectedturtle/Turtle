"""What "it" is in "cancel it" and "make it 8": the timer, alarm, reminder, note, task or event that was made by your last wish."""
import datetime as dt
import re
import time

import tools

MAKERS = {"set_reminder", "note", "todo", "calendar", "focus", "pomodoro"}
_LEAD = rf"(?:(?:no|nope|wait|oh|oops|sorry|actually|okay|ok|please|hey|and|but|i mean|i meant|or rather|rather|{tools.CALLED}|(?:can|could|would|will) you) )*"
_IT = r"(?:it|that|this|(?:that|this) one|(?:that|this|the last) (?P<named>timer|alarm|reminder|note|task|event)|what you just (?:did|made|set|added))"
_ALL = r"(?:them|both|both of them|all of them|those|these|them both|them all)"
_FROM = r"(?: (?:from|off|out of|on) (?:my |the )?(?:to-?do list|list|calendar|notes))?"
CANCEL = re.compile(rf"{_LEAD}(?:cancel|delete|remove|undo|scrap|erase|take)(?: (?:{_IT}|(?P<all>{_ALL})))?{_FROM}(?: again| back)?(?P<both> (?:both|all)(?: of them)?)?(?: please)?")
CHANGE = re.compile(rf"(?P<lead>{_LEAD})(?P<verb>(?:make|change|move|set|put|push|shift|switch|reschedule|postpone|delay) (?:it|that|this|that one|this one|the time) )?(?P<rest>.+?)(?: (?:please|instead))*")
_CORRECTS = re.compile(r"\b(?:no|nope|wait|oops|sorry|actually|mean|meant|rather)\b")
_SHIFT = re.compile(rf"(?:back |by )?(?P<span>{tools._SPAN}) (?P<way>later|longer|more|earlier|sooner|shorter|less)")
WHICH = "Which one should I cancel? Say, for example: cancel my alarm at seven, or cancel all my reminders."
GONE = "That one isn't there any more."
# The AI knows only "clear all reminders", so your own words must speak of all of them.
EVERYTHING = re.compile(r"\b(?:all|every|everything|each|any|both|them|clear|reset)\b|\b(?:reminders|alarms|timers)\b", re.I)


def look(reminders) -> list:
    """Everything that "it" could be, right now."""
    import agenda
    import extras
    import todo
    with reminders.lock:
        items = [("reminder", dict(r)) for r in reminders.items]
    return items + [("note", n) for n in extras.notes()] + [("todo", t) for t in todo.open_tasks()] + [("calendar", e) for e in agenda.events()]


def new(before: list, after: list) -> list:
    left, found = list(before), []
    for one in after:
        if one in left:
            left.remove(one)
        else:
            found.append(one)
    return found


def _tidy(text: str) -> str:
    return " ".join(re.sub(r"[,!?;]|\.(?!\d)", " ", tools.without_sounds(text).lower().replace("\u2019", "'")).split())


def answer(text: str, made: list, reminders):
    """What to say when this was about what was just made, and what "it" is from now on. None: it was about something else."""
    words = _tidy(text)
    m = CANCEL.fullmatch(words)
    if m and m["named"] and not all(_is_a(m["named"], *one, exact="the last" in words) for one in made):
        return None                                             # "delete the last note" after a task was added
    if m and not (words.split()[-1] == "take" or re.search(r"\btake (?!.*\b(?:back|off|out of)\b)", words)):
        if len(made) > 1 and not (m["all"] or m["both"]):
            return f"You just gave me {len(made)}. Say cancel {'both' if len(made) == 2 else 'all of them'}, or tell me which one.", made
        return " ".join(_cancel(kind, one, reminders) for kind, one in made), []
    if len(made) != 1:
        return None
    m, (kind, one) = CHANGE.fullmatch(words), made[0]
    if not m or not (m["verb"] or _CORRECTS.search(m["lead"])) or kind not in ("reminder", "calendar"):
        return None
    before = look(reminders)
    said = _change_event(one, m["rest"]) if kind == "calendar" else _change_reminder(one, m["rest"], bool(m["verb"]), reminders)
    return said and (said, new(before, look(reminders)) or made)


def _is_a(name: str, kind: str, one, exact: bool) -> bool:
    if kind != "reminder":
        return name == {"note": "note", "todo": "task", "calendar": "event"}[kind]
    if not exact:                                                # "that alarm" may well be the timer
        return name in ("timer", "alarm", "reminder")
    said = one["text"].lower()
    return name == ("timer" if re.search(r"\btimer\b", said) else "alarm" if said.startswith("wake up") else "reminder")


def _cancel(kind, one, reminders) -> str:
    if kind == "reminder":
        return reminders.cancel(only=one)
    if kind == "note":
        import extras
        return "Cancelled, the note is gone." if extras.notes()[-1:] == [one] and extras.delete_notes(last_only=True) else GONE
    if kind == "todo":
        import todo
        return "Cancelled. " + todo.remove(one) if one in todo.open_tasks() else GONE
    import agenda
    return "Cancelled. " + agenda.remove("", only=one) if one in agenda.events() else GONE


def _only_a_time(words: str) -> bool:
    names = {*tools.WEEKDAYS, *tools.HOURS, *tools.NUMBER_WORDS, *tools._ORDINALS, *(name for month in tools._SHORT_MONTHS.items() for name in month)}
    return all(w in names or re.fullmatch(r"\d{1,2}(?::\d\d)?(?:am|pm|st|nd|rd|th)?|20\d\d|am|pm|[ap]\.m\.?|[amp]|at|on|in|the|of|for|to|past|half|quarter|oh|o'?clock|noon|midnight|midday|next|this|day|after|"
                                          r"today|tomorrow|tonight|morning|afternoon|evening|night|around|about|exactly|and|a|minutes", w) for w in words.replace("-", " ").split())


def _alarm(words: str):
    """The time in these words, and nothing else may be in them."""
    if not _only_a_time(words):
        return None
    found = tools.parse_reminder(f"set an alarm {words}")
    return found if found and found.get("text") == "Wake up! It's your alarm" and not found.get("repeat") else None


def _minutes(span: str):
    found = tools.parse_reminder(f"set a timer for {span}")
    return found.get("minutes") if found else None


def _change_reminder(one, rest: str, verb: bool, reminders):
    if "pomodoro" in one or "focus" in one or one.get("routine"):
        return None
    timer = re.search(r"\btimer\b", one["text"].lower())
    shift = _SHIFT.fullmatch(rest) or verb and re.fullmatch(rf"back (?:by )?(?P<span>{tools._SPAN})(?P<way>)", rest)
    if shift:
        minutes = _minutes(shift["span"])
        return minutes and reminders.move("reminder", minutes=-minutes if shift["way"] in ("earlier", "sooner", "shorter", "less") else minutes, only=one)
    span = re.fullmatch(rf"(?P<how>in |to |for )?(?P<span>{tools._SPAN})", rest)
    if timer and not span:
        span = re.fullmatch(rf"(?P<how>to |for )?(?P<span>{tools._NUMBER})", rest)
    if span and (timer or span["how"] == "in "):
        minutes = _minutes(span["span"])
        if not minutes:
            return None
        said = reminders.move("reminder", minutes=minutes - (one["due"] - time.time()) / 60, only=one)
        return f"Timer set for {tools._say_duration(minutes)} instead." if timer and said.startswith("Okay") else said
    if span:
        return None
    rest = re.sub(r"^(?:to|for|at|until|till) (?=\S)", "", rest)
    found = _alarm(f"for {rest}") or _alarm(rest)
    if found and found.get("at"):
        clock = found["at"]
        if re.fullmatch(r"\d{1,2}(?::\d\d)? am", clock) and not re.search(r"\b(?:am|a m|morning|night|a\.m)\b|\d ?am\b", rest):
            clock = clock[:-3]                                  # not said: the same half of the day as before
        return reminders.move("reminder", at=clock, day=found.get("day"), only=one)
    found = _alarm(f"{rest} at 12:34")                          # only a day
    return reminders.move("reminder", day=found["day"], only=one) if found and found.get("at", "").startswith("12:34") and found.get("day") else None


def _change_event(one, rest: str):
    import agenda
    rest = re.sub(r"^(?:to|for|until|till) (?=\S)", "", rest)
    bare = re.fullmatch(rf"(?:at )?(?:\d{{1,2}}(?::\d\d)?|{'|'.join(tools.HOURS)})(?: o'?clock)?", rest)
    day, hour, left = agenda.when_in(rest if re.match(r"at\b", rest) or not bare else f"at {rest}")
    if left.strip(" .") or not (day or hour):
        return None
    return agenda.move("", day, hour, bool(bare), only=one)
