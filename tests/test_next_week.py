""""Next week on Friday", "the 28th next month", "28 December next year", "a week from Friday": the right day goes into the calendar.
Run: .venv/Scripts/python.exe tests/test_next_week.py"""
import isolate  # noqa: F401
import datetime as dt
import types

import agenda
import brain
import tools

real = agenda.dt


def on(day):
    """Pretend that it is this day, half past six in the evening."""
    today = dt.date.fromisoformat(day)

    class Date(dt.date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    class Moment(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(today.year, today.month, today.day, 18, 30)
    agenda.dt = types.SimpleNamespace(date=Date, datetime=Moment, timedelta=dt.timedelta)


def saved(words):
    found = tools.quick_reply(words)
    if not found:
        return None
    one = found[1][0]
    assert one["type"] == "calendar", (words, found)
    return one["text"], one["date"], one["at"]


# ---- Thursday 24 December: everything around New Year
on("2026-12-24")
for words, want in (
        ("add trip next week on friday at 9", ("trip", "2027-01-01", "09:00")), ("add trip on friday next week at 9", ("trip", "2027-01-01", "09:00")), ("add trip friday next week", ("trip", "2027-01-01", "")),
        ("add dentist on friday at 3 pm next week", ("dentist", "2027-01-01", "15:00")), ("I have an exam next week on monday at 10", ("exam", "2026-12-28", "10:00")),
        ("add exam on sunday next week", ("exam", "2027-01-03", "")), ("add dentist on friday this week at 3 pm", ("dentist", "2026-12-25", "15:00")),
        ("add trip next month on the 28th", ("trip", "2027-01-28", "")), ("add trip on the 28th next month", ("trip", "2027-01-28", "")), ("add trip on the 28th of next month at 10", ("trip", "2027-01-28", "10:00")),
        ("add trip on the 5th of next month", ("trip", "2027-01-05", "")), ("add trip on the 28th of this month", ("trip", "2026-12-28", "")),
        ("add trip next year on 28 december", ("trip", "2027-12-28", "")), ("add trip on 28 december next year at 9", ("trip", "2027-12-28", "09:00")), ("add meeting next year on march 2nd at 9", ("meeting", "2027-03-02", "09:00")),
        ("add party on new year's eve next year", ("party", "2027-12-31", "")), ("add trip next week on 30 december", ("trip", "2026-12-30", "")),
        ("add meeting a week from friday at 9", ("meeting", "2027-01-01", "09:00")), ("add meeting two weeks from tomorrow at 9", ("meeting", "2027-01-08", "09:00")),
        ("add meeting on friday in a week at 9", ("meeting", "2027-01-01", "09:00")), ("add meeting on monday in two weeks", ("meeting", "2027-01-11", "")),
        ("add meeting in two weeks on friday at 9", ("meeting", "2027-01-08", "09:00")),
        # as before
        ("add gym in a week at 9", ("gym", "2026-12-31", "09:00")), ("add dentist on friday at 3", ("dentist", "2026-12-25", "15:00")), ("add dentist next monday at 3", ("dentist", "2026-12-28", "15:00")),
        ("add trip on 28 december 2027", ("trip", "2027-12-28", "")), ("add trip on the 28th", ("trip", "2026-12-28", "")), ("add trip on 3 january", ("trip", "2027-01-03", "")),
        ("add meeting about next week on monday at 9", ("meeting about next week", "2026-12-28", "09:00"))):
    assert saved(words) == want, (words, saved(words))
for words in ("add trip next month on friday", "add trip next year on friday", "add trip on the 5th next year"):         # which one? never simply tomorrow
    assert agenda.when_in(words)[0] is None, (words, agenda.when_in(words))

# ---- other days of the week, short months and leap years
for today, words, want in (("2026-12-21", "add trip next week on monday", "2026-12-28"), ("2026-12-27", "add trip next week on monday", "2026-12-28"), ("2026-12-27", "add trip next week on sunday", "2027-01-03"),
                           ("2026-12-27", "add trip on sunday this week", "2026-12-27"), ("2026-12-31", "add trip on friday this week", "2027-01-01"), ("2026-12-31", "add trip next month on the 1st", "2027-01-01"),
                           ("2027-01-31", "add trip next month on the 28th", "2027-02-28"), ("2026-11-10", "add trip next month on the 31st", "2026-12-31"), ("2027-06-15", "add trip next year on 29 february", "2028-02-29"),
                           ("2027-01-10", "add trip on 5 march this year", "2027-03-05")):
    on(today)
    assert saved(words) == ("trip", want, ""), (today, words, saved(words))
on("2027-01-10")
for words in ("add trip next month on the 31st", "add trip next month on the 30th", "add trip next year on 30 february"):           # there is no such day
    assert agenda.when_in(words)[0] is None, (words, agenda.when_in(words))

# ---- moving, reading and cancelling use the same day
on("2026-12-24")
agenda.add("exam", agenda.dt.date(2026, 12, 28), "10:00")
found = tools.quick_reply("move the exam to friday next week at 9")
assert found and found[1][0]["do"] == "move" and (found[1][0]["date"], found[1][0]["at"]) == ("2027-01-01", "09:00"), found
found = tools.quick_reply("what do I have on friday next week")
assert found == ("", [{"type": "calendar", "do": "read", "date": "2027-01-01"}]), found
assert tools.quick_reply("what do I have next week")[1][0]["span"] == "next_week"

# ---- reminders and alarms understand the same days
for words, day, what in (
        ("remind me on friday next week at 9 to call mom", "2027-01-01", "call mom"), ("remind me next week on friday at 9 to call mom", "2027-01-01", "call mom"), ("remind me to call mom on friday next week at 9", "2027-01-01", "call mom"),
        ("remind me to call mom next week on friday at 9", "2027-01-01", "call mom"), ("remind me at 9 on friday next week to call mom", "2027-01-01", "call mom"), ("next week on friday at 9 remind me to call mom", "2027-01-01", "call mom"),
        ("on friday next week remind me at 9 to call mom", "2027-01-01", "call mom"), ("remind me on friday this week at 9 to call mom", "2026-12-25", "call mom"),
        ("remind me on the 28th of next month at 9 to pay rent", "2027-01-28", "pay rent"), ("remind me to pay rent on the 28th next month at 9", "2027-01-28", "pay rent"), ("remind me next month on the 28th at 9 to pay rent", "2027-01-28", "pay rent"),
        ("remind me on 5 may next year at 9 to call mom", "2027-05-05", "call mom"), ("remind me next year on 28 december at 9 to call mom", "2027-12-28", "call mom"),
        ("remind me a week from friday at 9 to call mom", "2027-01-01", "call mom"), ("remind me on friday in a week at 9 to call mom", "2027-01-01", "call mom"), ("remind me two weeks from tomorrow at 9 to call mom", "2027-01-08", "call mom"),
        ("remind me on monday in two weeks at 9 to call mom", "2027-01-11", "call mom"), ("remind me in two weeks on monday at 9 to call mom", "2027-01-04", "call mom")):
    found = tools.quick_reply(words)
    assert found, words
    one = found[1][0]
    assert (one["type"], one.get("day"), one["text"]) == ("set_reminder", day, what) and tools._parse_clock_time(one["at"]).hour == 9, (words, one)
for words in ("set an alarm for friday next week at 7", "set an alarm for 7 on friday next week", "wake me up on friday next week at 7", "wake me up at 7 next week on friday"):
    one = tools.quick_reply(words)[1][0]
    assert (one["day"], one["text"]) == ("2027-01-01", "Wake up! It's your alarm") and tools._parse_clock_time(one["at"]).hour == 7, (words, one)
# the day belongs to what you want to hear, not to the reminder
for words, what in (("remind me at 5 pm to ask anna about friday next week", "ask anna about friday next week"), ("remind me at 5 pm to prepare for the 28th of next month", "prepare for the 28th of next month"),
                    ("remind me at 5 pm to plan next week", "plan next week")):
    one = tools.quick_reply(words)[1][0]
    assert one["text"] == what and "day" not in one, (words, one)
for words in ("remind me next month on friday at 9 to call mom", "remind me next week at 9 to call mom", "remind me next month on the 45th at 9 to call mom"):          # which day? never simply today
    found = tools.quick_reply(words)
    assert not found or found[1][0]["type"] != "set_reminder", (words, found)

# ---- the AI's idea of the day is replaced by the one you said, so that has to be right
thinker = brain.Brain(tools.Reminders())
thinker.ask = lambda *_, **__: {"say": "Okay.", "actions": [{"type": "calendar", "do": "add", "text": "Interview", "date": "2027-01-01", "at": "09:00"}]}
thinker.last_source = "claude"
thinker.handle("so my interview will be on friday next week at 9 in the morning, could you keep that for me")
assert [(event["text"], event["date"], event["time"]) for event in agenda.events() if event["text"] == "Interview"] == [("Interview", "2027-01-01", "09:00")]
agenda.dt = real
print("next week, next month, next year: ok")
