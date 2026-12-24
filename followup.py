"""What "it" is in "cancel it" and "make it 8": the timer, alarm, reminder, note, task or event that was made by your last wish."""
import datetime as dt
import re
import time

import store
import tools

MAKERS = {"set_reminder": "reminder", "focus": "reminder", "pomodoro": "reminder", "note": "note", "todo": "todo", "calendar": "calendar"}
_LEAD = rf"(?:(?:no|nope|wait|oh|oops|sorry|actually|okay|ok|please|hey|and|but|i mean|i meant|or rather|rather|{tools.CALLED}|(?:can|could|would|will) you) )*+"
_IT = r"(?:it|(?:that|this) one|(?:that|this|the last) (?P<named>timer|alarm|reminder|note|task|event)|what you just (?:did|made|set|added)|that|this)"
_ALL = r"(?:them|both|both of them|all of them|those|these|them both|them all)"
_FROM = r"(?: (?:from|off|out of|on) (?:my |the )?(?P<place>(?:to-?do |shopping )?list|to-?do|calendar|notes))?"
CANCEL = re.compile(rf"{_LEAD}(?:cancel|delete|remove|undo|scrap|erase|take)(?: (?:{_IT}|(?P<all>{_ALL})))?{_FROM}(?: again| back)?(?P<both> (?:both|all)(?: of them)?)?(?: please)?")
CHANGE = re.compile(rf"(?P<lead>{_LEAD})(?P<verb>(?:make|change|move|set|put|push|shift|switch|reschedule|postpone|delay|bring) (?:it|that|this|that one|this one|the time) )?(?P<rest>.+?)(?: (?:please|instead))*")
_CORRECTS = re.compile(r"\b(?:no|nope|wait|oops|sorry|actually|mean|meant|rather)\b")
_A_MOMENT = re.compile(r"(?:for )?(?:just )?(?:a|one) (?:minute|min|second|sec|moment)s?")
_SHIFT = re.compile(rf"(?:back |by )?(?P<span>{tools._SPAN}) (?P<way>later|longer|more|earlier|sooner|shorter|less)|(?P<to>back(?: by)?|by|(?:forward|up)(?: by)?) (?P<back>{tools._SPAN})")
_MANY = rf"(?:a|{'|'.join(sorted(tools.NUMBER_WORDS, key=len, reverse=True))}|\d{{1,3}})"
_DAYS_LATER = re.compile(rf"(?:back |by )?(?P<many>{_MANY}) (?P<unit>day|week)s? (?P<way>later|earlier|sooner)|(?P<to>back(?: by)?|by|(?:forward|up)(?: by)?) (?P<many2>{_MANY}) (?P<unit2>day|week)s?")
_SPOKEN = {"half an hour": "30 minutes", "a quarter of an hour": "15 minutes", "an hour and a half": "90 minutes", "one and a half hours": "90 minutes"}
_STOP_IT = re.compile(rf"{_LEAD}(?:stop|end|turn off|switch off) (?:it|that)|{_LEAD}(?:turn|switch) (?:it|that) off(?: again)?(?: please)?")
_PAUSE_IT = re.compile(rf"{_LEAD}pause (?:it|that)(?: please)?")
WHICH = "Which one should I cancel? Say, for example: cancel my alarm at seven, or cancel all my reminders."
GONE = "That one isn't there any more."
ONLY_HERE = "I only delete things when you ask me at the laptop."
# The AI knows only "clear all reminders", so your own words must speak of all of them ("I don't need it any more, that's all" does not).
EVERYTHING = re.compile(r"\b(?:reminders|alarms|timers|them|both|everything)\b|\ball (?:of (?!it\b|that\b|this\b)|my\b|the\b)|\b(?:every|each)(?: single)? (?:one|alarm|reminder|timer)\b", re.I)


class Made:
    """The things your last wish made, and how you said it."""
    phone = False                           # said on the phone: reminders may be cancelled, everything else stays

    def __init__(self, items=(), day=False, unit=""):
        self.when = time.monotonic()
        self.items = list(items)            # (kind, the thing itself)
        self.day = day                      # you named a day
        self.unit = unit                    # you said "in 10 minutes", so "make it 15" means minutes too; "" after a clock time

    def __bool__(self):
        return bool(self.items)


def _look(kind: str, reminders) -> list:
    if kind == "reminder":
        with reminders.lock:
            return [dict(r) for r in reminders.items]
    if kind == "note":
        import extras
        return extras.notes()
    if kind == "todo":
        import todo
        return todo.open_tasks()
    import agenda
    return agenda.events()


def look(actions: list, reminders):
    """What there is before these actions, of the kinds they make. None: nothing is made, or a list is in use and can't be compared."""
    if reminders.unread:
        return None                             # saved ones that are read in later are not new
    kinds = {MAKERS[a["type"]] for a in actions if isinstance(a, dict) and isinstance(a.get("type"), str) and a["type"] in MAKERS}
    before, held = {}, store.held()
    for kind in kinds:
        before[kind] = _look(kind, reminders)
    if not held and store.held():
        store.start_watching()                  # only this look failed: the action itself may still work
        return None
    return before or None


def _unit(words: str) -> str:
    units = re.findall(r"\b(hour|hr|minute|min|second|sec)s?\b", words.lower())
    return {"h": "hours", "m": "minutes", "s": "seconds"}[units[0][0]] if units else "minutes"


def made(actions: list, before, reminders, text="") -> Made:
    """What is new since that look."""
    if not before:
        return Made()
    held, found = store.held(), []
    for kind, old in before.items():
        for one in _look(kind, reminders):
            if one in old:
                old.remove(one)
            else:
                found.append((kind, one))
    if not held and store.held():
        store.start_watching()
        return Made()
    times = [a for a in actions if isinstance(a, dict) and a.get("type") == "set_reminder"]
    return Made(found, any(a.get("day") for a in times), _unit(text) if any(a.get("minutes") for a in times) else "")


def _tidy(text: str) -> str:
    return " ".join(re.sub(r"[,!?;]|\.(?!\d)", " ", tools.plain_meridiem(tools.without_sounds(text).lower()).replace("\u2019", "'")).split())


def answer(text: str, it: Made, reminders):
    """What to say when this was about what was just made, and what "it" is from now on. None: it was about something else."""
    if len(text) > 200:
        return None
    words = _tidy(text)
    m = CANCEL.fullmatch(words)
    if m and not (words.split()[-1] == "take" or re.search(r"\btake (?!.*\b(?:back|off|out of)\b)", words)):
        return _cancel_it(m, words, it, reminders)
    if len(it.items) != 1:
        return None
    if _STOP_IT.fullmatch(words) or _PAUSE_IT.fullmatch(words):
        kind, one = it.items[0]
        if kind != "reminder" or one not in _look(kind, reminders) or _name(kind, one) == "reminder" and "focus" not in one["text"].lower() or time.monotonic() - it.when > LONG_AGO or tools._alarm_just_rang():
            return None                                         # the music, or what rings now
        return (f"I can't pause {'an alarm' if _name(kind, one) == 'alarm' else 'a timer'}. Say cancel it to stop it.", it) if _PAUSE_IT.fullmatch(words) else (_cancel(kind, one, reminders), Made())
    in_numbers = words
    for said, minutes in _SPOKEN.items():
        in_numbers = in_numbers.replace(said, minutes)
    m, (kind, one) = CHANGE.fullmatch(in_numbers), it.items[0]
    about = re.fullmatch(rf"{_LEAD}(?:it's |it is |that's )?(?:to|about|that(?= (?:i|we|my|the|our)\b)) (\S.*)", words)
    if about and not _only_a_time(about[1]) and kind == "reminder" and one["text"] == "Your reminder" and about[1] not in ("it", "this", "that", "what", "who", "whom", "which") and not tools.LIST_NAME.fullmatch(text.strip()):                  # "Remind me at 5." - "To call Mom."
        return reminders.name_it(one, text.strip(" .!?")[-len(about[1]):] if text.lower().strip(" .!?").endswith(about[1]) else about[1]), Made()
    if kind == "calendar" and not one["time"] and _only_a_time(words):                   # "Dentist on Friday." - "At 3."
        import agenda
        said = _change_event(one, words)[0] if not agenda.when_in(words)[0] else None
        return (said, Made()) if said else None
    if not m or kind not in ("reminder", "calendar") or _A_MOMENT.fullmatch(m["rest"]) and not m["verb"] and "wait" in m["lead"]:
        return None
    if not (m["verb"] or _CORRECTS.search(m["lead"]) or _SHIFT.fullmatch(m["rest"]) or _DAYS_LATER.fullmatch(m["rest"])):
        return None
    before = {kind: _look(kind, reminders)}
    said, day = _change_event(one, m["rest"]) if kind == "calendar" else _change_reminder(one, m["rest"], it, reminders)
    if not said:
        return None
    after = made([], before, reminders)
    after.day, after.unit = it.day or day, _unit(words) if it.unit and re.search(r"\b(?:hour|min|sec)", words) else it.unit
    return said, after or it


def _cancel_it(m, words: str, it: Made, reminders):
    place = {"calendar": "calendar", "notes": "note"}.get(m["place"], "todo") if m["place"] else None
    if place and any(kind != place for kind, _ in it.items) or m["named"] and any(_name(*one) != m["named"] for one in it.items):
        timed = m["named"] in ("timer", "alarm", "reminder") and all(kind == "reminder" for kind, _ in it.items)
        if place or not timed or "the last" in words:
            return None                                         # "delete the last note" after a task was added
        if any(_name("reminder", r) == m["named"] for r in _look("reminder", reminders) if ("reminder", r) not in it.items):
            return f"Do you mean the {_name(*it.items[0])} you just set, or your {m['named']}? Say cancel it for the one you just set.", it
    several = m["all"] or m["both"]
    if several and len(it.items) == 1:
        return None                                             # "all of them" is more than the one that was just made
    if len(it.items) > 1 and not several:
        return f"You just gave me {len(it.items)}. Say cancel {'both' if len(it.items) == 2 else 'all of them'}, or tell me which one.", it
    if it.phone and any(kind != "reminder" for kind, _ in it.items):
        return ONLY_HERE, it
    return " ".join(_cancel(kind, one, reminders) for kind, one in reversed(it.items)), Made()


# ------------------------------------------------------------------ "Tell me which one."
LONG_AGO = 120                                  # seconds: after that it is no answer any more
_PLACES = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "fourth": 3, "4th": 3, "last": -1}


class Asked:
    """What Turtle asked back: what you wanted, and the things it read out, in that order."""
    phone = False                           # as in Made

    def __init__(self, action: dict, choices: list):
        self.action, self.choices, self.when, self.day = action, list(choices), time.monotonic(), dt.date.today()


def nothing_asked(reminders):
    """Before a new wish: nothing has been read out yet."""
    import agenda
    reminders.choices = []
    agenda.choices.clear()


def asked(actions: list, notes: list, reminders):
    """The question in this answer that your next sentence may answer, or None."""
    if len(actions) != 1 or not isinstance(actions[0], dict) or not notes:
        return None
    action, said = actions[0], notes[-1]
    if action.get("type") == "reminders" and action.get("do") in ("cancel", "move") and "ell me which one" in said and " and " not in str(action.get("kind")):
        return Asked(action, reminders.choices) if reminders.choices else None
    if action.get("type") == "reminders" and action.get("do") == "list" and said.startswith("Your reminders:"):
        return Asked(action, _look("reminder", reminders))             # "cancel the first one"
    if action.get("type") == "todo" and action.get("do") in ("read", "show"):
        import todo
        return Asked({"type": "todo", "do": "list"}, todo.open_tasks()) if todo.open_tasks() else None
    if action.get("type") == "note" and action.get("do") == "read":
        return Asked({"type": "note", "do": "list"}, _look("note", reminders)) if _look("note", reminders) else None
    if action.get("type") == "reminders" and action.get("do") == "when":
        return Asked(action, []) if action.get("kind") in ("reminder", "alarm", "timer") and all(isinstance(action.get(k), str) for k in ("start", "what", "own", "text", "bare")) else None
    if action.get("type") == "calendar":
        import agenda
        if action.get("do") in ("remove", "move") and "ell me which" in said and agenda.choices:
            return Asked(action, agenda.choices)
        if action.get("do") == "read" and any(agenda.choices):
            return Asked({"type": "calendar", "do": "list"}, agenda.choices)
        if action.get("do") == "add" and said.startswith("Which day is"):
            return Asked(action, [])
    return None


def choose(text: str, it: Asked, reminders):
    """What to say when this answers the question, and what is still asked. None: it is about something else."""
    words = _tidy(text)
    if len(words.split()) > 9 or time.monotonic() - it.when > LONG_AGO:
        return None
    if it.action["do"] == "list" and not re.search(r"\b(?:one|it|that|this|cancel|delete|remove|\w+ task)\b", words) or it.action["do"] == "list" and re.fullmatch(rf"{_LEAD}(?:that's|that is) (?:all|it|okay|ok|fine)(?: thanks| thank you)?", words):
        return None                                     # nothing was asked: "never mind", "that's all"
    if re.fullmatch(rf"{_LEAD}(?:none|neither|nothing|never ?mind|forget it|no)(?: of (?:them|those|these))?(?: please| thanks| thank you)?", words) or words in ("no", "nope") \
            or re.fullmatch(rf"{_LEAD}(?:that's|that is) (?:all|it|okay|ok|fine)(?: thanks| thank you)?", words):
        return "Okay, I changed nothing.", None
    calendar, do = it.action["type"] == "calendar", it.action["do"]
    if it.action["type"] in ("todo", "note"):
        return _from_the_list(words, it)
    if calendar and do == "list" and len(it.choices) == 1:                              # "Tomorrow you have: Dentist." - "Cancel it." - "Move it to 4."
        change = CHANGE.fullmatch(words)
        gone = CANCEL.fullmatch(words)
        if gone and re.search(r"\b(?:it|that|this)\b", words) and gone["place"] in (None, "calendar") and not gone["all"] and not gone["named"] and not re.search(r"\btake (?!.*\b(?:off|out of)\b)", words):
            return (ONLY_HERE, it) if it.phone else (_cancel("calendar", it.choices[0], reminders), None)
        if change and change["verb"]:
            said, _ = _change_event(it.choices[0], change["rest"])
            return (said, None) if said else None
    if tools._QUESTION.match(re.sub(rf"^{_LEAD}", "", words)) or re.search(r"\b(?:is|are|was|were|does|do|did)\b", words):
        return None
    if do == "when":
        return _the_day_first(words, it)
    if do == "list" and (not re.match(rf"{_LEAD}(?:cancel|delete|remove) ", words) or re.search(r"\b(?:alarm|reminder|timer|event|note|task)s?\b", words)):
        return None                                     # nothing was asked: only "cancel the first one" is about the list
    if not it.choices:
        return _the_day(re.sub(rf"^{_LEAD}(?:it's |it is |that's )?", "", words), it, reminders)
    kinds = set(re.findall(r"\b(alarm|timer|reminder|event|task|note|routine|mode)s?\b", words))
    if kinds - ({"event"} if calendar else {str(it.action.get("kind") or "reminder").rstrip("s")}):
        return None                                     # "Cancel the call reminder." - "Cancel my last alarm."
    verb = r"(?:cancel|delete|remove) " if do != "move" else r"(?:move|change) "
    said = re.sub(rf"^{_LEAD}(?:{verb})?(?:it's |it is |that's )?", "", re.sub(r" please$", "", words))
    many, named = len(it.choices), re.fullmatch(r"(?:the )?(both|all)(?: of)?(?: them| these| those)?(?: (two|three|four))?|(?:them|these|those) (both|all)", said)
    if named and None in it.choices:
        return None
    if named and it.phone and do != "move":
        return ONLY_HERE, it
    if named:
        if do == "move":
            return "I move one at a time. Tell me which one.", Asked(it.action, it.choices)
        if "both" in said and many != 2 or named[2] and {"two": 2, "three": 3, "four": 4}[named[2]] != many:
            return f"There are {many}. Say all of them, or tell me which one.", Asked(it.action, it.choices)
        modes = [one for one in it.choices if one.get("routine")]              # "study mode every day" has its own stop
        done = [_cancel("calendar" if calendar else "reminder", one, reminders) != GONE for one in it.choices if one not in modes]
        return f"Cancelled {sum(done)}.{' One has changed meanwhile, so it is still there.' if not all(done) else ''}{' Your timed modes stay.' if modes else ''}", None
    said = re.sub(r"^(?:the |my )?(?:ones? )?(?:about |with |on |for |called |named |that says )?(?:the )?|(?: ones?| alarm| reminder| timer| event)$", "", said).strip()
    one = _picked(said, it, reminders, calendar)
    if one is None or one not in _look("calendar" if calendar else "reminder", reminders):
        return None                                     # changed meanwhile: the sentence speaks for itself
    action = it.action
    if calendar:
        import agenda
        if do in ("remove", "list"):
            return (ONLY_HERE, it) if it.phone else (_cancel("calendar", one, reminders), None)
        day, hour = str(action.get("date") or ""), str(action.get("at") or "")
        return agenda.move("", dt.date.fromisoformat(day) if day else None, hour, action.get("bare") is True and bool(hour), only=one), None
    if do == "move":
        return reminders.move(str(action.get("kind") or "alarm"), at=str(action.get("at") or ""), day=action.get("day"), minutes=float(action.get("minutes") or 0), only=one), None
    answer = reminders.cancel(only=one)
    return (f"Cancelled the one {tools._say_when(dt.datetime.fromtimestamp(one['due']))}." if answer == "Cancelled." else answer), None


def _picked(said: str, it: Asked, reminders, calendar: bool):
    """The one of the choices that these words name, or None."""
    many = len(it.choices)
    if said in _PLACES:
        place = _PLACES[said]
        return it.choices[place] if place < many and (place >= 0 or many <= 4) else None      # four are read out
    key = (lambda e: (e["date"], e["time"])) if calendar else (lambda r: r["due"])
    if said in ("earlier", "later", "shorter", "longer") and many == 2 and None not in it.choices:
        return (min if said in ("earlier", "shorter") else max)(it.choices, key=key)
    if said in ("", "it", "that", "this"):
        return None
    said = re.sub(r" ?\bo'?clock$", "", said)
    clock = re.fullmatch(rf"(?:at )?({'|'.join(tools.HOURS)})(?: (thirty|fifteen|forty five|ten|twenty))?( [ap]m)?", said)           # "seven", "seven thirty"
    if clock:
        said = f"{tools.HOURS[clock[1]]}{ {'thirty': ':30', 'fifteen': ':15', 'forty five': ':45', 'ten': ':10', 'twenty': ':20'}.get(clock[2], '')}{clock[3] or ''}"
    if calendar:
        import agenda
        day, hour, rest = agenda.when_in(f"at {said}" if re.fullmatch(r"\d{1,2}(?::\d\d)?(?: ?[ap]\.?m\.?)?", said) else said)
        rest = {w for w in re.findall(r"\w+", rest.lower()) if w not in ("the", "my", "one", "on", "at", "with", "a", "an")}
        fits = [e for e in it.choices if e and (day or hour or rest) and (day is None or e["date"] == day.isoformat()) and (not hour or e["time"] == hour) and rest <= set(re.findall(r"\w+", e["text"].lower()))]
    else:
        with reminders.lock:
            found = reminders._meant(str(it.action.get("kind") or "any").rstrip("s"), tools._plain_times(said))        # a list of all kinds: "the next one" may be an alarm
        fits = [r for r in it.choices if not isinstance(found, str) and r in found[0]] or [r for r in it.choices if all(tools._has_word(r["text"], w) for w in said.split())]
    return fits[0] if len(fits) == 1 else None


def _from_the_list(words: str, it: Asked):
    """"Remove the first one", "the second one is done", right after the list was read."""
    nth = "|".join(_PLACES)
    done = re.fullmatch(rf"{_LEAD}(?:(?:the )?({nth}) (?:one|task) is (?:done|finished)|(?:mark|check|tick)(?: off)? the ({nth}) (?:one|task)(?: off| as done| as finished| done)?|i(?: have|'ve)? (?:did|done|finished) the ({nth}) (?:one|task))(?: please)?", words)
    gone = re.fullmatch(rf"{_LEAD}(?:cancel|delete|remove) the ({nth})(?: one)?(?: please)?", words)
    if not done and not gone:
        return None
    place = _PLACES[next(g for g in (done or gone).groups() if g)]
    if place >= len(it.choices):
        return f"There are only {len(it.choices)}." if len(it.choices) > 1 else "There is only one.", None
    if gone and it.phone:
        return ONLY_HERE, it
    one = it.choices[place]
    if it.action["type"] == "note":
        return ("I can delete only the last note, or all of them.", None) if not gone or one != it.choices[-1] else (_cancel("note", one, None), None)
    import todo
    if one not in todo.open_tasks():
        return GONE, None
    if place < 0 and len(it.choices) > 6:
        return None                                     # only six are read out
    if gone:
        return todo.remove(one, exactly=True), None
    todo.set_done(one)
    left = len(todo.open_tasks())
    return f"Well done! {one} is finished. {f'{left} left.' if left else 'That was the last one.'}", None


def _the_day(words: str, it: Asked, reminders):
    """"Which day is dentist?" - "On Friday at 3"."""
    import agenda
    day, hour, rest = agenda.when_in(words)
    if not day or re.sub(r"\b(?:on|at|the|in|for)\b", "", rest).strip():
        return None
    return agenda.run({**it.action, "date": day.isoformat(), "at": hour or it.action.get("at")}, reminders), None


def _with(wish: str, action: dict, time: str) -> str:
    """The time put into the wish: "remind me" + "at 5" + "to call mom", or at its end: "set an alarm for friday at 7"."""
    return wish.replace(action["start"], f"{action['start']} {time}", 1) if action["what"] else f"{wish} {time}"


_TIME_WORD = re.compile(r"\d{1,4}(?::\d\d)?(?:am|pm|st|nd|rd|th)?|am|pm|[ap]\.m\.?|[amp]|at|on|in|by|the|of|for|to|past|half|quarter|oh|o'?clock|noon|midnight|midday|next|this|coming|days?|after|every|each|everyday|daily|"
                        r"weeks?|weekdays?|weekends?|today|tomorrow|tonight|mornings?|afternoons?|evenings?|nights?|around|about|exactly|sharp|and|an?|minutes?|mins?|hours?|hrs?|seconds?|secs?|from|now")


def _nothing_but_time(words: str) -> bool:
    """"Tomorrow at 8", but not "volume 20" or "text Anna I'm coming at 8": those are new wishes."""
    names = {*tools.WEEKDAYS, *tools.HOURS, *tools.NUMBER_WORDS, *tools.MONTH_NAMES.split("|")}
    return all(w in names or w.removesuffix("s") in tools.WEEKDAYS or _TIME_WORD.fullmatch(w) for w in words.replace("-", " ").split())


def _another_day_now(it: Asked) -> bool:
    """Midnight came between the question and the answer: "tomorrow" is not the day you meant any more."""
    return bool(it.action["day"]) and dt.date.today() != it.day


def whole(text: str, it: Asked):
    """"When should I remind you?" - "At five.": the wish with its time, "remind me at five to call Mom". None: that was no time."""
    action = it.action
    if action["do"] != "when" or time.monotonic() - it.when > LONG_AGO:
        return None
    said = re.sub(rf"^{_LEAD}(?:(?:make|set) it |it's |(?:let's )?(?:say|make it) |maybe |how about )?", "", re.sub(r"(?: please| thanks| thank you)+$", "", _tidy(text)))
    if not said or len(said.split()) > 9 or not _nothing_but_time(said) or _another_day_now(it):
        return None
    if action["kind"] == "timer":
        said, sure = "for " + re.sub(r"^(?:for|in) ", "", said), "for 5 minutes"
    else:
        said, sure = re.sub(r"^for ", "", said), "at 5"
        if re.fullmatch(rf"(?:{tools._SPAN}|(?:half )?an hour|{tools._NUMBER} (?:days?|weeks?))(?: from now)?", said):
            said = f"in {said}"
        elif re.match(rf"(?:the \d|(?:{tools.MONTH_NAMES}|{'|'.join(tools.WEEKDAYS)})\b)", said):
            said = f"on {said}"
        elif not re.match(r"(?:at|in|on|by|around|about|next|this|every|each|tomorrow|today|tonight|after)\b", said):
            said = f"at {said}"
    repeat, day, rest = tools._which_day(said)
    wish = action["bare"] if repeat or day or rest != said else action["text"]            # another day than the one you said first
    full = _with(wish, action, said)
    found, right = tools.parse_reminder(full), tools.parse_reminder(_with(wish, action, sure))
    if not found or not right or found["type"] != "set_reminder" or found.get("text") != right.get("text"):         # there were other words in it
        return None
    return full.replace(action["what"], action["own"], 1) if action["what"] else full


def _the_day_first(words: str, it: Asked):
    """"When should I remind you?" - "Tomorrow.": the time is still missing."""
    if _another_day_now(it) and _nothing_but_time(words):
        return "It's a new day now. Say it again with the day, please.", None
    if it.action["kind"] == "timer" or not _only_a_time(words) and not re.fullmatch(rf"in {tools._NUMBER} (?:days?|weeks?)", words):
        return None
    more = tools.asks_when(_with(it.action["bare"], it.action, words))
    if not more or not more["day"] or more["what"] != it.action["what"]:
        return None
    return tools.when_question(more), Asked({**more, "own": it.action["own"]}, [])


def _name(kind: str, one) -> str:
    if kind != "reminder":
        return {"note": "note", "todo": "task", "calendar": "event"}[kind]
    return "timer" if tools._is_timer(one) else "alarm" if tools._is_alarm(one) else "reminder"


def _cancel(kind, one, reminders) -> str:
    if kind == "reminder":
        return reminders.cancel(only=one)
    if kind == "note":
        import extras
        return "Cancelled, the note is gone." if extras.notes()[-1:] == [one] and extras.delete_notes(last_only=True) else GONE
    if kind == "todo":
        import todo
        return "Cancelled. " + todo.remove(one, exactly=True) if one in todo.open_tasks() else GONE
    import agenda
    return "Cancelled. " + agenda.remove("", only=one) if one in agenda.events() else GONE


# ------------------------------------------------------------------ another time
def _only_a_time(words: str) -> bool:
    names = {*tools.WEEKDAYS, *tools.HOURS, *tools.NUMBER_WORDS}
    return all(w in names or re.fullmatch(r"\d{1,2}(?::\d\d)?(?:am|pm)?|am|pm|[ap]\.m\.?|[amp]|at|on|in|the|of|for|to|past|half|quarter|oh|o'?clock|noon|midnight|midday|next|this|day|after|"
                                          r"today|tomorrow|tonight|morning|afternoon|evening|night|around|about|exactly|and|a|minutes", w) for w in words.replace("-", " ").split())


def _alarm(words: str):
    """The time in these words, and nothing else may be in them."""
    if not _only_a_time(words):
        return None
    found = tools.parse_reminder(f"set an alarm {words}")
    return found if found and re.fullmatch(r"Wake up! It's your (?:[a-z ]+ )?alarm", str(found.get("text"))) and not found.get("repeat") else None


def _minutes(span: str):
    found = tools.parse_reminder(f"set a timer for {span}")
    return found.get("minutes") if found else None


def _shift(rest: str):
    """"ten minutes later" -> 10, "an hour earlier" -> -60."""
    m = _SHIFT.fullmatch(rest)
    minutes = m and _minutes(m["span"] or m["back"])
    return minutes and (-minutes if m["way"] in ("earlier", "sooner", "shorter", "less") or (m["to"] or "").startswith(("forward", "up")) else minutes)


def _days(rest: str) -> int:
    """"a week later" -> 7, "two days earlier" -> -2, and 0 for anything else."""
    m = _DAYS_LATER.fullmatch(rest)
    if not m:
        return 0
    many = m["many"] or m["many2"]
    days = int((1 if many == "a" else int(many) if many.isdigit() else tools.NUMBER_WORDS[many]) * (7 if (m["unit"] or m["unit2"]) == "week" else 1))
    return -days if m["way"] in ("earlier", "sooner") or (m["to"] or "").startswith(("forward", "up")) else days


def _date(rest: str):
    """The date in it ("the 25th", "May ninth", "Friday next week") and the other words."""
    import agenda
    low = re.sub(r"^on ", "", tools.dates_in_digits(f"on {rest}").lower())
    low = re.sub(r"^the (?=\d+(?:st|nd|rd|th)\b)", "on the ", low)
    day, m = agenda.day_in_a_period(low)
    if not day:
        day, m = agenda.date_in(low)
    return (day, " ".join(f"{low[:m.start()]} {low[m.end():]}".split())) if day else (None, rest)


def _change_reminder(one, rest: str, it: Made, reminders):
    """(what to say or None, whether you named a day)"""
    if "pomodoro" in one or "focus" in one or one.get("routine"):
        return None, False
    now, timer = time.time(), re.search(r"\btimer\b", one["text"].lower())
    if _SHIFT.fullmatch(rest):
        minutes = _shift(rest)
        return minutes and reminders.move("reminder", minutes=minutes, only=one), False
    days = _days(rest)
    if days:
        if timer or one.get("repeat"):
            return None, False
        when = dt.datetime.fromtimestamp(one["due"]) + dt.timedelta(days=days)
        if when < dt.datetime.now():
            return "That's in the past, so I didn't change it.", True
        return reminders.move("reminder", day=when.date().isoformat(), only=one), True
    span = re.fullmatch(rf"(?P<how>in |to |for )?(?P<span>{tools._SPAN})", rest)
    if it.unit and not span:                                    # "make it 10": in the unit you used before
        number = re.fullmatch(rf"(?:to |for )?({tools._NUMBER})", rest)
        span = number and re.fullmatch(r"(?P<how>)(?P<span>.+)", f"{number[1]} {it.unit}")
    if span:
        minutes = _minutes(span["span"]) if timer or it.unit or span["how"] == "in " else None
        said = minutes and reminders.move("reminder", minutes=minutes - (one["due"] - now) / 60, only=one, length=minutes)
        return (f"Timer set for {tools._say_duration(minutes)} instead." if said and timer and said.startswith("Okay") else said), False
    date, rest = _date(re.sub(r"^(?:to|for|until|till) (?=\S)", "", rest))
    if date and not rest:
        return reminders.move("reminder", day=date.isoformat(), only=one), True
    rest = re.sub(r"^at (?=\S)", "", rest)
    found = _alarm(f"for {rest}") or _alarm(rest)
    if not (found and found.get("at")):
        found = _alarm(f"{rest} at 12:34")                      # only a day
        only_day = found and found.get("at", "").startswith("12:34") and found.get("day") and not date
        return (reminders.move("reminder", day=found["day"], only=one), True) if only_day else (None, False)
    clock, day = found["at"], date.isoformat() if date else found.get("day")
    if re.fullmatch(r"\d{1,2}(?::\d\d)? am", clock) and not re.search(r"\b(?:am|a m|morning|night|midnight|a\.m)\b|\d ?am\b", rest):
        clock = clock[:-3]                                      # not said: the same half of the day as before
    if day or it.day or one.get("repeat"):
        return reminders.move("reminder", at=clock, day=day, only=one), bool(day)
    old = dt.datetime.fromtimestamp(one["due"])                 # no day was ever named: the next time the clock shows it
    both = [tools._parse_clock_time(c) for c in ((f"{clock} pm", f"{clock} am") if re.fullmatch(r"(?:[1-9]|1[0-2])(?::\d\d)?", clock) else (clock,))]
    if None in both:
        return None, False
    late = dt.timedelta(days=1)                                 # from 9 pm to "12" is midnight, not noon
    when = min(both, key=lambda w: min(abs(dt.datetime.combine(old.date(), w.time()) + more - old) for more in ((dt.timedelta(), late) if w.hour == 0 and old.hour >= 19 else (dt.timedelta(),))))
    return reminders.move("reminder", at=f"{when:%I:%M %p}", day=when.date().isoformat(), only=one), False


def _change_event(one, rest: str):
    import agenda
    if _SHIFT.fullmatch(rest):
        minutes = _shift(rest)
        if not (minutes and one["time"]):
            return None, False
        when = dt.datetime.fromisoformat(f"{one['date']}T{one['time']}") + dt.timedelta(minutes=minutes)
        return agenda.move("", when.date(), f"{when:%H:%M}", only=one), False
    days = _days(rest)
    if days:
        return agenda.move("", dt.date.fromisoformat(one["date"]) + dt.timedelta(days=days), "", only=one), False
    rest = re.sub(r"^the (?=\d+(?:st|nd|rd|th)\b)", "on the ", re.sub(r"^(?:to|for|until|till) (?=\S)", "", rest))
    bare = re.fullmatch(rf"(?:at )?(?:\d{{1,2}}(?::\d\d)?|{'|'.join(tools.HOURS)})(?: o'?clock)?", rest)
    day, hour, left = agenda.when_in(rest if re.match(r"at\b", rest) or not bare else f"at {rest}")
    if left.strip(" .") or not (day or hour):
        return None, False
    return agenda.move("", day, hour, bool(bare), only=one), bool(day)
