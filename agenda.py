"""
agenda.py - your calendar: "I have a meeting tomorrow at 3", "what do I have today?".

Saved in data/calendar.json, only on this laptop (it isn't connected to Google or Outlook).
Turtle tells you 15 minutes before something starts.
"""

import calendar
import datetime as dt
import logging
import re
import threading
import time

import config
import store

WARN_MINUTES = 15
MAX_EVENTS = 500
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
_lock = threading.RLock()
choices = []                                    # the ones read out in "There are 2: ... Tell me which one" (see followup.py)
_said = set()                # events that were announced when that couldn't be saved
log = logging.getLogger("turtle.agenda")


def _file():
    return config.DATA_DIR / "calendar.json"


def events() -> list:
    """Every event, soonest first: {"text", "date": "2026-12-20", "time": "15:00" or "", "warn": seconds or 0}."""
    good = []
    for e in store.read_json(_file(), list):
        try:
            dt.date.fromisoformat(e["date"])
            if e.get("time") and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", e["time"]):       # changed by hand: "15", "15:00+04:00"
                continue
            good.append({"text": str(e["text"])[:120], "date": e["date"], "time": e.get("time") or "", "warn": float(e.get("warn") or 0)})
        except (KeyError, TypeError, ValueError):
            continue
    return sorted(good, key=lambda e: (e["date"], e["time"]))


def _save(items):
    old = (dt.date.today() - dt.timedelta(days=60)).isoformat()
    kept, today = [e for e in items if e["date"] >= old], dt.date.today().isoformat()
    past = sorted((e for e in kept if e["date"] < today), key=lambda e: e["date"])[:max(0, len(kept) - MAX_EVENTS)]           # only what is over makes room
    store.write_json(_file(), [e for e in kept if e not in past])


def _start(event) -> dt.datetime:
    return dt.datetime.fromisoformat(f"{event['date']}T{event['time'] or '00:00'}")


def clock(when) -> str:
    return (f"{when:%I:%M %p}" if when.minute else f"{when:%I %p}").lstrip("0")


def day_name(day: dt.date) -> str:
    ahead = (day - dt.date.today()).days
    if ahead in (0, 1):
        return ("today", "tomorrow")[ahead]
    return f"on {day:%A}" if 1 < ahead < 7 else f"on {day:%A}, {day.day} {day:%B}"


def _describe(event, with_day=False) -> str:
    return event["text"] + (f" {day_name(_start(event).date())}" if with_day else "") \
        + (f" at {clock(_start(event))}" if event["time"] else "")


# ------------------------------------------------------------------ understanding days and times
EVENT = (r"(?:meeting|appointment|event|exam|test|class|lesson|lecture|seminar|call|interview|party|dinner|lunch|breakfast|dentist|doctor|"
         r"birthday|flight|train|match|game|concert|gym|training|workout|deadline|presentation|date|trip|holiday|wedding|shift|haircut)")
_DAY = rf"(?:(?:on |this |next )?(?:{'|'.join(DAYS)})|day after tomorrow|the day after tomorrow|tomorrow|today|tonight)"
_YEAR = r"(?:,? (20\d\d)\b)?"
_WEEKDAY = rf"(?:on )?(?:(?:this |next )?(?:{'|'.join(DAYS)}),? )?"             # "on Friday, December 25": the date decides
# not the "7 may" in "at 7 may" or "7 maybe 8"
_DATE = (rf"{_WEEKDAY}(?:on )?(?:the )?(?<!at )(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({'|'.join(MONTHS)})\b{_YEAR}|{_WEEKDAY}({'|'.join(MONTHS)}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b{_YEAR}|"
         rf"(?:(?:on )?(?:{'|'.join(DAYS)}),? |on |(?<=\bremind me )|(?<=\balarm )for )the (\d{{1,2}})(?:st|nd|rd|th)\b(?! time)|(?:on )?\b(\d{{1,2}})[./](\d{{1,2}})[./](20\d\d)\b|(?:on )?\b(20\d\d)-(\d\d)-(\d\d)\b")
_UNTIL = (r"\b(?:from|between|at) (\d{1,2}(?::[0-5]\d)?) ?([ap]\.?m\b\.?)? ?(?:to|until|till|and|-|–) ?"
          r"(\d{1,2}(?::[0-5]\d)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b(?! (?:days?|weeks?|people|minutes?|hours?)\b) ?([ap]\.?m\b\.?)?(?: o'?clock)?(?![\w:])")
_TIME = r"\b(?:at|from|around|by) (\d{1,2}(?::[0-5]\d)?) ?(am|pm|a\.?m\.?|p\.?m\.?|o'?clock)?(?![\w:])|\b(\d{1,2}(?::[0-5]\d)?) ?(am|pm|a\.m\.|p\.m\.)(?!\w)|\b(?:at )?(noon|midnight)\b"


# The ones that have the same date every year
HOLIDAYS = ((r"christmas eve", (12, 24)), (r"christmas(?: day)?", (12, 25)), (r"boxing day", (12, 26)), (r"new year'?s eve", (12, 31)), (r"new year(?:'?s)?(?: day)?", (1, 1)),
            (r"halloween", (10, 31)), (r"valentine'?s day", (2, 14)))
_HOLIDAY = rf"(?P<how>\bon |\bfor )(?P<holiday>{'|'.join(words for words, _ in HOLIDAYS)})\b(?!'|-)(?: morning\b)?(?! (?:shopping|party|dinner|lunch|gifts?|presents?|card|tree|songs?|music|movie|eve)\b)"


def date_in(low: str):
    """The date in a sentence ("on december 25", "3 may 2027", "on the 5th", "5.1.2027") and where it stands: (date or None, match)."""
    m, today, day = re.search(_DATE, low), dt.date.today(), None
    if not m:
        m = re.search(_HOLIDAY, low)
        if not m or m["how"] == "for " and (not re.search(r"\balarms?\b|\bwake me\b", low) or re.search(rf"\b{_DAY}\b", low) or re.search(r"\bto [a-z]", low[:m.start()])):
            return None, None                   # "buy gifts for Christmas" is no date
        month, number = next(date for words, date in HOLIDAYS if re.fullmatch(words, m["holiday"]))
        day = dt.date(today.year, month, number)
        return (day if day >= today else day.replace(year=today.year + 1)), m
    number, month = m.group(1) or m.group(5), m.group(2) or m.group(4)
    try:
        if month:
            year = m.group(3) or m.group(6)
            day = dt.date(int(year or today.year), MONTHS.index(month) + 1, int(number))
            if day < today and not year:
                day = day.replace(year=today.year + 1)
        elif m.group(7):
            year, number_of_month = today.year, today.month
            for _ in range(12):                 # "on the 31st": the next month that has one
                try:
                    day = dt.date(year, number_of_month, int(m.group(7)))
                    if day >= today:
                        break
                except ValueError:
                    pass
                number_of_month += 1
                if number_of_month > 12:
                    year, number_of_month = year + 1, 1
        elif m.group(8):
            first, second, year = (int(m.group(n)) for n in (8, 9, 10))
            day = dt.date(year, second, first) if second <= 12 else dt.date(year, first, second)       # the day comes first, unless it can't
        else:
            day = dt.date(*(int(m.group(n)) for n in (11, 12, 13)))
    except ValueError:
        day = None
        if month and MONTHS.index(month) == 1 and int(number) == 29 and not (m.group(3) or m.group(6)):          # the next year that has one
            day = next((d for y in range(today.year, today.year + 9) if calendar.isleap(y) and (d := dt.date(y, 2, 29)) >= today), None)
    return day, m


def ahead_in(low: str):
    """"in 3 days", "in two weeks", "in an hour": (date or None, "15:00" or "", match)."""
    from tools import NUMBER_WORDS
    m = re.search(rf"\bin (\d{{1,3}}|{'|'.join(sorted(NUMBER_WORDS, key=len, reverse=True))}) (minute|hour|day|week|month)s?\b(?:'s? time\b)?", low)
    if not m:
        return None, "", None
    many, unit, now = NUMBER_WORDS.get(m.group(1)) or int(m.group(1)), m.group(2), dt.datetime.now()
    if unit in ("minute", "hour"):
        then = now + dt.timedelta(minutes=many * (60 if unit == "hour" else 1))
        return then.date(), f"{then:%H:%M}", m
    if unit == "month":
        years, month = divmod(now.month - 1 + many, 12)
        first = dt.date(now.year + years, month + 1, 1)
        last = (first + dt.timedelta(days=31)).replace(day=1) - dt.timedelta(days=1)
        return first.replace(day=min(now.day, last.day)), "", m
    return now.date() + dt.timedelta(days=many * (7 if unit == "week" else 1)), "", m


# "next week on Friday", "the 28th of next month", "28 December next year"; not "a meeting about next week"
_PERIOD = r"(?<!about )(?<!plan )(?<!planning )(?<!prepare )(?<!discuss )\b(?:(?:in|of|for|during) )?(next|this) (week|month|year)\b(?!['\u2019-])"
_WEEKS = r"(?:a|one|two|three|four|[1-4]) weeks?"
_WEEKS_FROM = rf"\b({_WEEKS}) (?:from|after) (?={_DAY}\b)"                             # "a week from Friday"
_DAY_IN_WEEKS = rf"\b({'|'.join(DAYS)}) in ({_WEEKS})\b(?:' time)?"                  # "on Friday in a week"


def _how_many_weeks(words: str) -> int:
    from tools import NUMBER_WORDS
    first = words.split()[0]
    return 1 if first == "a" else int(first) if first.isdigit() else NUMBER_WORDS[first]


def _in_period(day, m, which: str, unit: str):
    """A date that date_in() found, moved into "next month" or "next year". None: there is no such day, or it is not clear which one."""
    today, holiday = dt.date.today(), "holiday" in m.groupdict()
    only_number = not holiday and bool(m.group(7))                     # "on the 28th"
    if unit == "week" or not only_number and unit == "month" or not holiday and any(m.group(n) for n in (3, 6, 8, 11)):
        return day                                                     # the date itself says more
    try:
        if unit == "year":
            year = today.year + (which == "next")
            if only_number:
                return None
            return day.replace(year=year) if holiday else dt.date(year, MONTHS.index(m.group(2) or m.group(4)) + 1, int(m.group(1) or m.group(5)))
        years, month = divmod(today.month - 1 + (which == "next"), 12)
        return dt.date(today.year + years, month + 1, int(m.group(7)))
    except ValueError:
        return None


def when_in(text: str):
    """Take the day and time out of a sentence: (date or None, "15:00" or "", the rest of the words)."""
    from tools import HOURS, _plain_times
    text = re.sub(r"(?<=\d)(?=[ap]\.?m\b)", " ", re.sub(r"\s+", " ", text), flags=re.IGNORECASE)                       # "9am to 11am"
    text = re.sub(r"(?<!from )(?<!between )(?<!at )(?<![\w:.,/-])(\d{1,2}(?::[0-5]\d)?(?: ?[ap]\.?m\.?)?) ?(?:to|until|till|-|\u2013) ?(\d{1,2}(?::[0-5]\d)? ?[ap]\.?m\b)", r"from \1 to \2", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b(from|between|at) ({'|'.join(HOURS)}) (to|until|till|and) ({'|'.join(HOURS)})\b(?! (?:days?|weeks?|people|minutes?|hours?)\b)",
                  lambda m: f"{m[1]} {HOURS[m[2].lower()]} {m[3]} {HOURS[m[4].lower()]}", text, flags=re.IGNORECASE)
    low = _plain_times(text.lower())
    low = re.sub(r"\b(at|from|around|by) (" + "|".join(HOURS) + r")\b", lambda m: f"{m.group(1)} {HOURS[m.group(2)]}", low)
    if len(low) == len(text):                       # nothing rewritten: keep the capitals you would expect
        low_text = text
    else:
        low_text = low
    today, hour = dt.date.today(), ""

    def cut(match):
        nonlocal low, low_text
        low_text = low_text[:match.start()] + " " + low_text[match.end():]
        low = low[:match.start()] + " " + low[match.end():]

    weeks = 0
    m = re.search(_WEEKS_FROM, low)
    if m:
        weeks = _how_many_weeks(m.group(1))
        cut(m)
    else:
        m = re.search(_DAY_IN_WEEKS, low)
        if m:
            weeks = _how_many_weeks(m.group(2))
            low, low_text = (s[:m.end(1)] + " " + s[m.end():] for s in (low, low_text))
    day, m = date_in(low)
    period = re.search(_PERIOD, low)
    which, unit = (period.group(1), period.group(2)) if period else ("", "")
    if period and m:
        day = _in_period(day, m, which, unit)
    impossible = m and day is None                  # "Friday June 31": then the Friday does not count either
    if day:
        cut(m)
        if period:
            cut(re.search(_PERIOD, low))
    elif not impossible:
        day, hour, m = ahead_in(low)
        if m:
            cut(m)
            named = re.search(rf"\bon ({'|'.join(DAYS)})\b", low) if m.group(2) == "week" else None        # "in two weeks on Friday"
            if named:
                day += dt.timedelta(days=DAYS.index(named.group(1)) - day.weekday())
                cut(named)
    m = re.search(_UNTIL, low)                          # "from 3 to 5 pm": only the start is kept
    if m:
        half = m.group(2) or ""
        if not half and m.group(4) and int(m.group(1).split(":")[0]) % 12 < int(HOURS.get(m.group(3)) or m.group(3).split(":")[0]) % 12:
            half = m.group(4)                           # "from 11 to 1 pm" starts in the morning
        low, low_text = (s[:m.start()] + f"at {m.group(1)} {half}" + s[m.end():] for s in (low, low_text))
    evening = re.search(r"\b(tonight|evening|night|afternoon)\b", low)
    morning = re.search(r"\bmorning\b", low)
    night = re.search(r"\b(?:tonight|night)\b(?! (?:shift|shifts|bus|train|flight|school|class|market|work|duty|club|out)\b)", low)                # not "the night shift"
    tonight = night or re.search(r"\btoday\b", low)
    if day is None and not impossible:
        m = re.search(rf"\b{_DAY}\b", low)
        if m:
            word = m.group(0)
            if "after tomorrow" in word:
                day = today + dt.timedelta(days=2)
            elif word == "tomorrow":
                day = today + dt.timedelta(days=1)
            elif word in ("today", "tonight"):
                day = today
            else:
                weekday = DAYS.index(word.split()[-1])
                day = today + dt.timedelta(days=(weekday - today.weekday()) % 7 or 7)
                if (which, unit) == ("next", "week"):                  # Monday to Sunday
                    day = today + dt.timedelta(days=7 - today.weekday() + weekday)
                elif unit == "week" and weekday == today.weekday():     # "on Sunday this week", said on a Sunday
                    day = today
                elif which == "next":                                   # "next month on Friday": which one?
                    day = None
            if day:
                cut(m)
                if unit:
                    cut(re.search(_PERIOD, low))
    if day and weeks:
        day += dt.timedelta(days=7 * weeks)
    m = None if hour else re.search(_TIME, low)
    if m:
        after_midnight = False
        if m.group(5):
            hour = "12:00" if m.group(5) == "noon" else "00:00"
            after_midnight = m.group(5) == "midnight" and tonight
        else:
            h, _, minute = (m.group(1) or m.group(3)).partition(":")
            h, half = int(h), (m.group(2) or m.group(4) or "")[:1]
            if half == "p" and h < 12:
                h += 12
            elif h == 12 and (half == "a" or half != "p" and (morning or night)):
                h, after_midnight = 0, bool(night) and not morning
            elif half not in ("a", "p") and not morning and (1 <= h <= 7 or evening and h <= 11):
                h += 12                             # "a meeting at 3" is in the afternoon
            hour = f"{h:02d}:{minute or '00'}" if h <= 23 else ""
        if hour:
            cut(m)
        if hour and after_midnight and day:                 # "tonight at 12" is already tomorrow's date
            day += dt.timedelta(days=1)
    # next to the day or the time (cut out above, so there is a gap), but not the evening in "parents evening"
    rest = re.sub(r"\b(?:in the |this )(?:morning|afternoon|evening)\b|(?:(?<=\s\s)|(?<=^\s))(?:morning|afternoon|evening)\b|\bat night\b", " ", low_text, flags=re.IGNORECASE)
    rest = re.sub(r"\s+", " ", rest).strip(" ,.!?")
    return day, hour, re.sub(r"\s+(?:on|at|for|the)$", "", rest)


_ONE_MONTH = "|".join(MONTHS)
_NUMBERED = rf"(?:\d{{1,2}}(?:st|nd|rd|th)?(?: of)? (?:{_ONE_MONTH})|(?:{_ONE_MONTH}) (?:the )?\d{{1,2}}(?:st|nd|rd|th)?)"
_ONE_DAY = "|".join(DAYS)
_IN_A_PERIOD = re.compile("|".join(rf"\b(?:on )?{words}\b(?!['\u2019-])" for words in (
    rf"(?:{_ONE_DAY}),? (?:of |in )?(?:next|this) week", rf"(?:next|this) week,? (?:on )?(?:{_ONE_DAY})",
    r"the \d{1,2}(?:st|nd|rd|th),? (?:of |in )?(?:next|this) month", r"(?:next|this) month,? on the \d{1,2}(?:st|nd|rd|th)",
    rf"(?:the )?{_NUMBERED},? (?:of |in )?(?:next|this) year", rf"(?:next|this) year,? on (?:the )?{_NUMBERED}",
    rf"{_WEEKS} (?:from|after) (?:{_ONE_DAY}|today|tomorrow)", rf"in {_WEEKS},? on (?:{_ONE_DAY})", rf"(?:{_ONE_DAY}) in {_WEEKS}(?: time)?")))


def day_in_a_period(low: str):
    """"on Friday next week", "the 28th of next month", "a week from Friday": the date and where it stands, or (None, None)."""
    m = _IN_A_PERIOD.search(low)
    day, hour, rest = when_in(re.sub("^the ", "on the ", m[0])) if m else (None, "", "")
    return (day, m) if day and not hour and not rest else (None, None)


# ------------------------------------------------------------------ questions about a day: a small AI often counts wrong
_HOW_LONG = re.compile(r"how (?:long|many (?:more )?(?P<unit>days|weeks|hours|minutes))(?: (?:is it|are there|are left|do (?:i|we) have))?(?: left)? (?:until|till|to|before) (?P<what>.+)")
_SINCE = re.compile(r"how (?:long|many (?P<unit>days|weeks))(?:(?: is it| has it been| have passed)? since| ago (?:was|is)) (?P<what>.+)")
_WHAT_DAY = re.compile(r"(?:what|which)(?:'s| is)? (?:the )?(?:day|date|weekday)(?: of the week)?(?P<how> is| was| will)?(?: it)?(?: on| be)? (?P<what>.+)")
_WITH_YEAR = re.compile(rf"(?:the )?(?:(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({'|'.join(MONTHS)})|({'|'.join(MONTHS)}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?),? ((?:1[89]|20)\d\d)")


def _the_one_before(day, words: str):
    """The last Friday, 1 December or 5th that has been, when `day` is the next one."""
    if words in DAYS:
        before = day - dt.timedelta(days=7)
        return before if before < dt.date.today() else before - dt.timedelta(days=7)
    if re.fullmatch(r"(?:the )?\d{1,2}(?:st|nd|rd|th)", words):
        month = day
        while True:
            month = month.replace(day=1) - dt.timedelta(days=1)      # the last day of the month before
            if month.day >= day.day:
                return month.replace(day=day.day)
    if re.search(rf"\b(?:{'|'.join(MONTHS)})\b", words) or any(re.fullmatch(name, words) for name, _ in HOLIDAYS):
        try:
            return day.replace(year=day.year - 1)
        except ValueError:                        # 29 February
            return None
    return None


def _only_a_day(words: str, been=False):
    """The date when these words are a day and nothing else: "friday", "the 31st", "new year". Otherwise None.
    been: "what day was 1 December" is about the last one, not the next."""
    today = dt.date.today()
    if words == "yesterday":
        return today - dt.timedelta(days=1)
    m = _WITH_YEAR.fullmatch(words)
    if m:
        try:
            return dt.date(int(m[5]), MONTHS.index(m[2] or m[3]) + 1, int(m[1] or m[4]))
        except ValueError:                        # 30 February
            return None
    if been:
        words = re.sub(rf"^last (?=(?:{'|'.join(DAYS)})$)", "", words)
    day, hour, rest = when_in(f"on {words}")
    named = re.search(rf"\b({'|'.join(DAYS)})\b", words)
    if not day or hour or rest not in ("", "on", "on the") or named and DAYS.index(named[1]) != day.weekday():       # "Friday the 13th"
        return None
    return _the_one_before(day, words) if been and day > today else day


def about_a_day(t: str):
    """The answer to "how many days until new year", "how long until 6 pm", "what day is 5 may", "what week is it", or None."""
    from tools import _say_duration
    now, today = dt.datetime.now(), dt.date.today()
    m = re.fullmatch(r"(?:what|which) (year|month|week)(?: of the year)? is it(?: now)?", t)
    if m:
        return {"year": f"It's {now.year}.", "month": f"It's {now:%B} {now.year}.", "week": f"It's week {now.isocalendar()[1]}."}[m[1]]
    in_full = "{0:%A}, {0:%B} {0.day}, {0.year}".format

    def in_weeks(many):
        parts = [f"{many} {unit}{'s' * (many != 1)}" for many, unit in zip(divmod(many, 7), ("week", "day")) if many]
        return f" That's {' and '.join(parts)}." if m["unit"] == "weeks" else ""
    m = _WHAT_DAY.fullmatch(t)
    day = _only_a_day(m["what"], been=m["how"] == " was") if m else None
    if day:
        return f"That's {in_full(day)}."
    m = _SINCE.fullmatch(t)
    day = _only_a_day(m["what"], been=True) if m else None
    if day and day <= today:
        ago = (today - day).days
        return f"That {('is today', 'was yesterday')[ago]}." if ago < 2 else f"It's {ago} days since {in_full(day)}.{in_weeks(ago)}"
    m = _HOW_LONG.fullmatch(t)
    if not m:
        return None
    day = _only_a_day(m["what"]) if m["unit"] in (None, "days", "weeks") else None
    if day:
        ahead = (day - today).days
        if ahead < 2:
            return f"That is {('today', 'tomorrow')[ahead]}." if ahead >= 0 else None
        return f"It's {ahead} days until {in_full(day)}.{in_weeks(ahead)}"
    day, hour, rest = when_in(f"at {m['what']}")                   # "6 pm", "friday at 5"
    if rest not in ("", "at") or m["unit"] in ("days", "weeks") or not hour and not (day and m["unit"]):
        return None
    now = now.replace(second=0, microsecond=0)
    then = now.replace(hour=int(hour[:2] or 0), minute=int(hour[3:] or 0)) + dt.timedelta(days=(day - today).days if day else 0)
    if not day and then < now:
        then += dt.timedelta(days=1)
    minutes = round((then.timestamp() - now.timestamp()) / 60)         # real minutes, also in a night when the clocks change
    if minutes < 1:
        return None if minutes else "That is now."
    name = {"": "", "00:00": "midnight", "12:00": "noon"}.get(hour, clock(then))
    if day:
        name = day_name(day).removeprefix("on ") + (f" at {name}" if name else "")
    if minutes >= 48 * 60 and not m["unit"]:
        days, hours = divmod(round(minutes / 60), 24)
        return f"It's about {days} days{f' and {_say_duration(hours * 60)}' if hours else ''} until {name}."
    hours, rest = divmod(minutes, 60)
    return f"It's {' and '.join(_say_duration(part) for part in (hours * 60, rest) if part)} until {name}."


# ------------------------------------------------------------------ changing and reading it
def add(text, day: dt.date, hour="", instead=None) -> str:
    """instead: the event this one replaces, in one step, so a failure can't lose it."""
    text = " ".join(str(text).split()).strip(" .,")[:120]
    text = text[:1].upper() + text[1:] or "Something"
    if not dt.date.today() - dt.timedelta(days=1) <= day <= dt.date.today() + dt.timedelta(days=3650):
        return "That date is too far away. I keep dates up to ten years ahead."
    event = {"text": text, "date": day.isoformat(), "time": hour, "warn": 0}
    start, now = _start(event), dt.datetime.now()
    if hour and start < now - dt.timedelta(minutes=1):
        return f"That time has already passed {day_name(day)}."
    if hour:
        early = start.timestamp() - WARN_MINUTES * 60        # real minutes, also in a night when the clocks change
        event["warn"] = early if early > now.timestamp() + 300 else start.timestamp()
    with _lock:
        saved = [e for e in events() if e != instead]
        if any((e["text"].lower(), e["date"], e["time"]) == (text.lower(), event["date"], hour) for e in saved):
            return f"{_describe(event, True)} is already in your calendar."
        if not instead and sum(e["date"] >= dt.date.today().isoformat() for e in saved) >= MAX_EVENTS:
            return f"Your calendar is full: I keep {MAX_EVENTS} events. Remove one first, then tell me again."
        _save(saved + [event])
        clash = next((e for e in saved if hour and e["date"] == event["date"] and e["time"]
                      and abs((_start(e) - start).total_seconds()) < 1800), None)
    return f"{'Moved' if instead else "It's in your calendar"}: {_describe(event, True)}." + (f" Careful, you also have {_describe(clash)}." if clash else "")


def on_day(day: dt.date) -> list:
    return [e for e in events() if e["date"] == day.isoformat()]


def read(day=None, span="day", reminders=None) -> str:
    today = dt.date.today()
    day = day or today
    if span == "next":
        coming = [e for e in events() if _start(e) >= dt.datetime.now() or (not e["time"] and e["date"] >= today.isoformat())]
        return f"Next: {_describe(coming[0], True)}." if coming else "There's nothing coming up in your calendar."
    if span in ("week", "next_week"):
        first = today if span == "week" else today + dt.timedelta(days=7 - today.weekday())        # next week: Monday to Sunday
        last = (first + dt.timedelta(days=7 if span == "week" else 6)).isoformat()
        coming = [e for e in events() if first.isoformat() <= e["date"] <= last]
        if not coming:
            return "Your next seven days are free." if span == "week" else "Next week is free."
        more = f" And {len(coming) - 6} more." if len(coming) > 6 else ""
        return f"{'In the next seven days' if span == 'week' else 'Next week'}: " + ". ".join(_describe(e, True) for e in coming[:6]) + "." + more
    if span in ("weekend", "next_weekend"):                 # Saturday and Sunday; on a Sunday, this weekend is today
        first = today + dt.timedelta(days=5 - today.weekday() + (7 if span == "next_weekend" else 0))
        coming = [e for e in events() if max(first, today).isoformat() <= e["date"] <= (first + dt.timedelta(days=1)).isoformat()]
        name = "This weekend" if span == "weekend" else "Next weekend"
        more = f" And {len(coming) - 6} more." if len(coming) > 6 else ""
        return f"{name}: " + ". ".join(_describe(e, True) for e in coming[:6]) + "." + more if coming else f"{name} is free."
    found = [_describe(e) for e in on_day(day)]
    choices[:] = on_day(day)[:8]
    for r in reminders.items if reminders else []:
        due = dt.datetime.fromtimestamp(r["due"])
        if due.date() == day:
            found.append(f"a reminder, {r['text']}, at {clock(due)}")
            choices.append(None)                 # read out too, but not from the calendar
    name = day_name(day)
    name = name[:1].upper() + name[1:]
    more = f" And {len(found) - 8} more." if len(found) > 8 else ""
    return f"{name} you have: " + ". ".join(found[:8]) + "." + more if found else f"{name} you have nothing in your calendar."


def find(words: str) -> list:
    """Coming events that match these words."""
    said = {w for w in re.findall(r"\w+", words.lower()) if w not in ("the", "my", "a", "an", "with", "to")}
    today = dt.date.today().isoformat()
    ahead = [e for e in events() if e["date"] >= today]
    found = [e for e in ahead if said and said <= set(re.findall(r"\w+", e["text"].lower()))]
    kinds = {"appointment", "event", "meeting", "class", "lesson"}
    named = said - kinds                         # "my dentist appointment" is saved as "Dentist", but "my meeting with Anna" is not "Class with Anna"
    return found or [e for e in ahead if named and named == set(re.findall(r"\w+", e["text"].lower())) - {"the", "my", "a", "an", "with", "to"}]


def remove(words: str, only=None) -> str:
    """only: exactly this event."""
    day, hour, rest = when_in(words)
    with _lock:
        matches = [only] if only else [e for e in find(rest) if (day is None or e["date"] == day.isoformat()) and (not hour or e["time"] == hour)]
        if not matches:
            return f"I can't find {rest or 'that'} in your calendar."
        if len(matches) > 1:
            choices[:] = matches
            return f"There are {len(matches)}: " + ". ".join(_describe(e, True) for e in matches[:4]) + (". Tell me which day." if len({e["date"] for e in matches}) == len(matches) else ". Tell me which one.")
        _save([e for e in events() if e != matches[0]])
    return f"I took {_describe(matches[0], True)} out of your calendar."


def move(words: str, new_day=None, new_hour="", bare=False, only=None) -> str:
    """"Move my dentist appointment to Friday": what you don't name, the day or the time, stays the same."""
    day, hour, rest = when_in(words)
    with _lock:
        matches = [e for e in events() if e == only] if only else [
            e for e in find(rest) if (day is None or e["date"] == day.isoformat()) and (not hour or e["time"] == hour)]
        if not matches:
            return f"I can't find {rest or 'that'} in your calendar."
        if len(matches) > 1:
            choices[:] = matches
            return f"There are {len(matches)}: " + ". ".join(_describe(e, True) for e in matches[:4]) + ". Tell me which one."
        old = matches[0]
        if bare and old["time"]:                       # "to 9": in the evening for a dinner, in the morning for a class
            was, hour = int(old["time"][:2]), int(new_hour[:2]) % 12
            near = min((h for h in (hour, hour + 12) if 6 <= h <= 23), key=lambda h: (abs(h - was), -h), default=int(new_hour[:2]))
            new_hour = f"{near:02d}{new_hour[2:]}"
        return add(old["text"], new_day or dt.date.fromisoformat(old["date"]), new_hour or old["time"], instead=old)


def pop_soon() -> list:
    """Sentences for events that are about to start. Each is said once."""
    now = time.time()
    with _lock:
        saved = events()
        due = [e for e in saved if e["warn"] and e["warn"] <= now and (e["text"], e["date"], e["time"]) not in _said]
        if not due:
            return []
        for e in due:
            e["warn"] = 0
        try:
            _save(saved)
        except OSError as error:                    # a full disk is no reason to miss the dentist
            log.error("The calendar could not be saved: %s", error)
            _said.update((e["text"], e["date"], e["time"]) for e in due)
    said = []
    for e in due:
        minutes = round((_start(e).timestamp() - now) / 60)
        if minutes >= -10:                          # not for things missed while the laptop was off
            said.append(f"{e['text']} starts in {minutes} minute{'s' if minutes != 1 else ''}." if minutes > 0
                        else f"{e['text']} starts now.")
    return said


# ------------------------------------------------------------------ understanding what you said
_MOVE = re.compile(r"(?:please )?(?:(?:can|could) you )?(?:please )?(?:move|change|reschedule|push|postpone|shift) (?:my |the )?(.+?)(?: please)?", re.I)
_A_CLOCK = r"(?:\d{1,2}(?::\d\d)?(?!\d|st|nd|rd|th|[./]|-\d)|half past|(?:a )?quarter (?:to|past)|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midnight)\b"


def _parse_move(raw: str):
    """"Move my dentist appointment from Friday to Monday", "move my flight to London to 5 pm"."""
    m = _MOVE.fullmatch(raw)
    if not m or re.search(r"\b(?:reminder|alarm|timer|list|note|volume|name|city|voice|mode)s?\b", raw, re.IGNORECASE):
        return None
    from tools import HOURS
    known = False
    for to in reversed(list(re.finditer(r" (?:to|until|till) ", m.group(1), re.IGNORECASE))):
        words, target = m.group(1)[:to.start()], m.group(1)[to.end():]
        words = re.sub(rf"\bfrom (?=\d|(?:{'|'.join(HOURS)})\b)", "at ", re.sub(r"['\u2019]s\b", "", words), flags=re.IGNORECASE)
        words = re.sub(r"\bfrom\b ?", "", words, flags=re.IGNORECASE)
        _, _, rest = when_in(words)
        here = bool(find(rest))
        if not here and not re.search(rf"\b{EVENT}\b", rest, re.IGNORECASE):
            continue
        known = known or here
        target = re.sub(r" o['\u2019]?clock\b", "", target, flags=re.IGNORECASE)
        target = re.sub(rf"^(?={_A_CLOCK})(?!\d+ (?:of )?(?:{'|'.join(MONTHS)}))", "at ", target, flags=re.IGNORECASE)
        target = re.sub(r"^(?:the )?(?=\d{1,2}(?:st|nd|rd|th)\b)", "on the ", target, flags=re.IGNORECASE)
        day, hour, left = when_in(target)
        part = re.search(r"\b(?:morning|afternoon|evening|night|tonight)\b", target, re.IGNORECASE)
        if (day or hour) and not left and (hour or not part):
            bare = bool(hour and not part and not re.search(r"(?:\b|(?<=\d))(?:[ap]\.?m|noon|midnight)\b|\b(?:at|around|by|from) (?:1[3-9]|2\d)\b|\b(?:1[3-9]|2\d|0\d):", target, re.IGNORECASE))
            return {"type": "calendar", "do": "move", "text": words, "date": day.isoformat() if day else "", "at": hour, **({"bare": True} if bare else {})}
    return {"type": "answer", "text": "To which day and time? Say, for example: move my meeting to Friday at 9 am."} if known else None


def parse(raw: str):
    """A calendar request as an action, or None."""
    raw = re.sub(r"\s+", " ", raw).strip(" .!?")
    raw = re.sub(r",? please$", "", raw, flags=re.IGNORECASE)
    low = raw.lower()
    book = r"(?:my |the )?(?:calendar|schedule|agenda|diary)"
    # --- reading it
    if re.match(r"(?:what|do i|am i|show|read|tell|check|when|how|is there)\b", low):
        m = re.fullmatch(rf"(?:when(?:'s| is)) (?:my |the )?(?:next )?(.*{EVENT}.*)", low)
        if m and find(m.group(1)):
            return {"type": "calendar", "do": "when", "text": m.group(1)}
        m = _HOW_LONG.fullmatch(low)                # "how many days until my exam"
        what = re.sub(r"^(?:my|the) ", "", m["what"]) if m else ""
        if what and find(what):
            return {"type": "calendar", "do": "when", "text": what, "count": True}
        if re.fullmatch(r"(?:what|when)(?:'s| is) my next (?:event|appointment|plan|thing)", low):
            return {"type": "calendar", "do": "read", "span": "next"}
        m = re.fullmatch(r"what(?:'s| is) my next (.{3,60})", low) or re.fullmatch(r"(?:when|what time|what day|which day)(?:'s| is| does| do i have) (?:my|the) (.{3,60}?)(?: start| begin| again)?", low)
        if m and find(m.group(1)):                  # only what is really in the calendar: "when is the concert?"
            return {"type": "calendar", "do": "when", "text": m.group(1)}
        if re.fullmatch(r"what(?:'s| is) (?:happening|going on|on|planned)(?: for me)? (?:this|next) week(?:end)?", low):
            low = f"what do i have {' '.join(low.split()[-2:])}"
        asks = re.match(rf"(?:what am i doing (?=on|today|tomorrow|tonight|this|next)|what(?:'s| is)(?: there)?(?: next| coming up)? (?:on|in) {book}|what(?:'s| is) {book}(?: like)?|what(?:'s| is) (?:my day|my week) like|what do i have(?: on| planned)?|"
                        rf"what have i got(?: on)?|(?:show|read|tell|check)(?: me)? {book}|do i have (?:anything|something|any (?:meetings?|events?|plans?|appointments?|exams?|class(?:es)?|lessons?))(?: on| planned)?|"
                        rf"am i (?:free|busy)|what(?:'s| is) next in {book})\b", low)
        if asks:
            day, hour, rest = when_in(("on" if re.search(r"\bon$", asks[0]) else "") + low[asks.end():])
            if re.search(r"\bnext\b", low[:asks.end()]):
                return {"type": "calendar", "do": "read", "span": "next"}
            weekend = re.search(r"\b(next |this |the )?weekend\b", low)
            if weekend:
                return {"type": "calendar", "do": "read", "span": "next_weekend" if weekend[1] == "next " else "weekend"}
            if re.search(r"\bnext week\b", low) and not day:
                return {"type": "calendar", "do": "read", "span": "next_week"}
            if re.search(r"\bweek\b", low) and not day:
                return {"type": "calendar", "do": "read", "span": "week"}
            if rest in ("", "for", "planned", "else") and (day or "what do i have" not in low and "what have i got" not in low):
                return {"type": "calendar", "do": "read", "date": (day or dt.date.today()).isoformat()}
        return None
    # --- moving something
    moving = _parse_move(raw)
    if moving:
        return moving
    # --- taking something out
    m = re.fullmatch(rf"(?:cancel|delete|remove|take) (.+?)(?: (?:from|out of|off) {book})?(?: (?:on |for )?({_DAY}))?", raw, re.IGNORECASE)
    if m and re.match(r"cancel|delete|remove|take", low):
        words = re.sub(rf"\s*(?:from|out of|off) {book}", "", raw.split(" ", 1)[1], flags=re.IGNORECASE)
        words = re.sub(rf"\b({_DAY})['\u2019]s\b", r"\1", words, flags=re.IGNORECASE)           # "tomorrow's meeting"
        named = re.search(rf"(?:from|out of|off) {book}\b", low)
        mine = re.match(r"cancel (?:my|the) ", low) or re.search(rf"\b{EVENT}\b", low)               # "cancel the car service": if it is in there
        if named or (mine and not re.search(r"\b(?:reminder|alarm|timer)s?\b", low) and find(when_in(words)[2])):
            return {"type": "calendar", "do": "remove", "text": words}
    # --- adding something
    one = rf"(?:(?:{'|'.join(MONTHS)}) \d{{1,2}}(?:st|nd|rd|th)?|\d{{1,2}}(?:st|nd|rd|th)? (?:{'|'.join(MONTHS)})|{'|'.join(DAYS)})"
    raw = re.sub(rf"\bfrom ({one}) (?:to|until|till) (?={one}\b)", r"on \1 until ", raw, flags=re.IGNORECASE)       # only the first day is kept as the date
    m = re.fullmatch(rf"(?:add|put|schedule|create|make|book|write|set up) (.+?) (?:to|in|into|on) {book}\b ?(.*)", raw, re.IGNORECASE)
    if m:
        day, hour, rest = when_in(f"{m.group(1)} {m.group(2)}")
    else:
        m = not re.search(r"\breminder\b", raw, re.IGNORECASE) and re.fullmatch(rf"(?:(?:add|schedule|create|make|book|set up)|i(?:'ve got| have|'ve)(?: got)?|there(?:'s| is)) (.*\b{EVENT}s?\b.*)", raw, re.IGNORECASE)
        if not m or re.match(r"make sure\b", low) or re.search(r"\b(?:remind|alarm|timer|note|list|playlist|if|because|when|every|used to)\b", low):
            return None
        day, hour, rest = when_in(m.group(1))
        if day is None and not hour:
            return None                             # "I have a meeting" alone: no day, so not for the calendar
    rest = re.sub(r"^(?:an?|the|my|that|that i have) ", "", rest, flags=re.IGNORECASE)
    if not rest or len(rest.split()) > 8 or re.search(r"[,;?]|\b(?:can|could|would) you\b", rest):
        return None                                 # a long story: the AI works out what you mean
    if re.fullmatch(r"(?:08|09):\d\d", hour) and re.fullmatch(r"(?:(?!meeting|call|class|exam|test|talk|about|plan|school)[\w']+ ){0,2}(?:party|dinner|concert|movie|cinema)(?: (?:with|at|in|for|by) .+)?", rest, re.IGNORECASE) \
            and not re.search(r"\d ?[ap]\.?m\b|\bmorning\b|\b0\d:", low):
        hour = f"{int(hour[:2]) + 12}{hour[2:]}"        # nobody has a party at 8 in the morning
    return {"type": "calendar", "do": "add", "text": rest, "date": day.isoformat() if day else "", "at": hour}


def run(action, reminders=None) -> str:
    do, text = action.get("do"), str(action.get("text") or "")
    try:
        day = dt.date.fromisoformat(str(action.get("date") or "")[:10])
    except ValueError:
        day = None
        named = str(action.get("date") or "").strip().lower()                       # an AI may write "25 December" or "friday"
        if named and not re.match(r"\d{4}-", named):
            day = when_in(named)[0] or date_in(f"on {named}")[0]
        if named and day is None and do in ("add", "move"):
            return f"Which day is {text or 'it'}? Say it again with the day."       # never simply today
    if do == "add":
        hour = str(action.get("at") or "").strip()
        if hour and not re.fullmatch(r"\d\d:\d\d", hour):
            hour = when_in(f"at {hour.lower()}")[1]                                  # "9 am", "noon"
        hour = hour if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour) else ""
        if not text.strip():
            return "What should I put in your calendar?"
        if re.search(r"\b(?:every|each)\b", text, re.IGNORECASE):
            return "The calendar can't repeat things, but I can remind you. Say, for example: remind me every Monday at 6 pm to go to the gym."
        if day is None:
            if not hour:
                return f"Which day is {text}? Say it again with the day."
            if date_in(text.lower())[1]:                    # "30 February"
                return "That date doesn't exist. Say it again with the right day."
            day = dt.date.today()                   # only a time: the next time the clock shows it
            if dt.datetime.combine(day, dt.time.fromisoformat(hour)) < dt.datetime.now():
                day += dt.timedelta(days=1)
        if day < dt.date.today():
            return "That day has already passed."
        return add(text, day, hour)
    if do == "remove":
        return remove(text)
    if do == "move":
        hour = str(action.get("at") or "")
        said = {w for w in re.findall(r"\w+", text.lower()) if w not in ("the", "my", "a", "an", "to")}
        fits = [r for r in reminders.items if said == set(re.findall(r"\w+", r["text"].lower())) - {"the", "my", "a", "an", "to"}] if reminders and said and not find(when_in(text)[2]) else []
        if len(fits) == 1:                                                         # no such event, but a reminder: "move call mom to 6"
            if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour) and action.get("bare") is True:
                hour = f"{(int(hour[:2]) - 1) % 12 + 1}{hour[2:]}"                  # morning or evening: like the old time
            return reminders.move("reminder", at=hour, day=day.isoformat() if day else None, only=fits[0])
        return move(text, day, hour if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour) else "", action.get("bare") is True and bool(hour))
    if do == "when":
        found = find(re.sub(r"\bnext\b", "", text))
        found = [e for e in found if not e["time"] or _start(e) >= dt.datetime.now()] or found          # the one of this morning is over
        ahead = (_start(found[0]).date() - dt.date.today()).days if found else 0
        count = f", in {ahead} days" if action.get("count") is True and ahead > 1 else ""
        return f"{_describe(found[0], True)}{count}." if found else "I can't find that in your calendar."
    return read(day, str(action.get("span") or "day"), reminders)
