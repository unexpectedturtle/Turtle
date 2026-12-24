""""How many days until New Year?", "what day is 5 May?": Turtle calculates it. A small AI often counts wrong.
Run: .venv/Scripts/python.exe tests/test_days_until.py"""
import isolate  # noqa: F401
import datetime as dt
import types

import agenda
import brain
import tools

real = agenda.dt


def on(day, clock=(18, 14)):
    today = dt.date.fromisoformat(day)

    class Date(dt.date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    class Moment(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(today.year, today.month, today.day, *clock)
    agenda.dt = types.SimpleNamespace(date=Date, datetime=Moment, timedelta=dt.timedelta)


on("2026-12-24")
for words, want in (
        ("How many days until New Year?", "It's 8 days until Friday, January 1, 2027."), ("how many days to new year's eve", "It's 7 days until Thursday, December 31, 2026."), ("how many days till christmas", "That is tomorrow."),
        ("how many days until Friday", "That is tomorrow."), ("how many days are left until 1 january", "It's 8 days until Friday, January 1, 2027."), ("how many days is it until 5 may", "It's 132 days until Wednesday, May 5, 2027."),
        ("Turtle, how many days until the 31st?", "It's 7 days until Thursday, December 31, 2026."), ("how many weeks until 1 march", "It's 67 days until Monday, March 1, 2027. That's 9 weeks and 4 days."),
        ("how many weeks until 7 january", "It's 14 days until Thursday, January 7, 2027. That's 2 weeks."), ("how many days until today", "That is today."), ("how long until christmas", "That is tomorrow."),
        ("what day is 1 january", "That's Friday, January 1, 2027."), ("What day is New Year's Eve?", "That's Thursday, December 31, 2026."), ("what day of the week is 5 may 2027", "That's Wednesday, May 5, 2027."),
        ("what day is the 31st", "That's Thursday, December 31, 2026."), ("what's the date on sunday", "That's Sunday, December 27, 2026."), ("what is the date tomorrow", "That's Friday, December 25, 2026."),
        ("what day is tomorrow", "That's Friday, December 25, 2026."), ("what day was yesterday", "That's Wednesday, December 23, 2026."), ("what day is the day after tomorrow", "That's Saturday, December 26, 2026."),
        ("what date is friday next week", "That's Friday, January 1, 2027."), ("what year is it", "It's 2026."), ("what month is it", "It's December 2026."), ("what week is it", "It's week 52."), ("what week of the year is it", "It's week 52."),
        ("how long until 8 pm", "It's 1 hour and 46 minutes until 8 PM."), ("how many hours until midnight", "It's 5 hours and 46 minutes until midnight."), ("how long until 6 pm", "It's 23 hours and 46 minutes until 6 PM."),
        ("how many minutes until 18:30", "It's 16 minutes until 6:30 PM."),
        ("how long until friday at 5 pm", "It's 22 hours and 46 minutes until tomorrow at 5 PM."), ("how long until monday at 9 am", "It's about 3 days and 15 hours until Monday at 9 AM."), ("how many hours until friday", "It's 5 hours and 46 minutes until tomorrow."),
        ("how many hours until sunday", "It's 53 hours and 46 minutes until Sunday."),
        # what has been: the last one, never next year's
        ("what day was 1 december", "That's Tuesday, December 1, 2026."), ("what day was christmas", "That's Thursday, December 25, 2025."), ("what day was the 5th", "That's Saturday, December 5, 2026."), ("what day was the 31st", "That's Saturday, October 31, 2026."),
        ("what date was sunday", "That's Sunday, December 20, 2026."), ("what date was last thursday", "That's Thursday, December 17, 2026."), ("what day was 28 december", "That's Sunday, December 28, 2025."),
        ("what day of the week was 5 may 1990", "That's Saturday, May 5, 1990."), ("what day was july 20th, 1969", "That's Sunday, July 20, 1969."), ("what day was 11 september 2001", "That's Tuesday, September 11, 2001."),
        ("how many days since 1 december", "It's 23 days since Tuesday, December 1, 2026."), ("how many weeks since 1 december", "It's 23 days since Tuesday, December 1, 2026. That's 3 weeks and 2 days."),
        ("how many days ago was 1 december", "It's 23 days since Tuesday, December 1, 2026."), ("how long has it been since new year", "It's 357 days since Thursday, January 1, 2026."), ("how many days since yesterday", "That was yesterday."),
        ("how many days since 11 september 2001", "It's 9235 days since Tuesday, September 11, 2001.")):
    for remote in (False, True):
        assert tools.quick_reply(words, remote=remote) == (want, []), (words, tools.quick_reply(words, remote=remote))
on("2027-01-01", (9, 0))
assert tools.quick_reply("what week is it")[0] == "It's week 53."                         # it began in December
assert tools.quick_reply("how many days until new year") == ("That is today.", [])
assert tools.quick_reply("how many days until christmas")[0] == "It's 358 days until Saturday, December 25, 2027."

# ---- not a question about a day
for words in ("how many days until the project is done", "how many days are in a year", "how many days until my birthday", "what day is good for a haircut", "what day is it in tokyo", "how long until the pizza is here",
              "what date is the war of 1812", "how many days until friday the 13th", "what day is the exam", "what year was the moon landing", "how long until i can go home", "how many days until 45 may",
              "what week is good for you", "how many hours until", "what day is 30 february", "what day was 30 february 1990", "how many days since i was born", "how long since we talked", "how many days since 1 january 2030",
              "how many days ago was the party", "what day was my exam", "how many days until 1 december 2020", "how long until yesterday", "what day was in 3 days"):
    found = tools.quick_reply(words)
    assert not found or not found[0], (words, found)

# ---- something in your calendar: the day, in the way it says it, and nothing for a stranger at a locked laptop
on("2026-12-24")
agenda.add("Physics exam", agenda.dt.date(2027, 1, 11), "10:00")
for words in ("how many days until my physics exam", "how many days until the physics exam"):
    assert tools.quick_reply(words) == ("", [{"type": "calendar", "do": "when", "text": "physics exam", "count": True}]), (words, tools.quick_reply(words))
assert agenda.run({"type": "calendar", "do": "when", "text": "physics exam", "count": True}) == "Physics exam on Monday, 11 January at 10 AM, in 18 days."
assert "days" not in agenda.run({"type": "calendar", "do": "when", "text": "physics exam"})
turtle = brain.Brain(tools.Reminders())
turtle.stranger = lambda: "locked"
assert "exam" not in turtle.handle("how many days until my physics exam")[0].lower()
assert turtle.handle("how many days until new year")[0].startswith("It's 8 days")
agenda.dt = real

# ---- a running timer or alarm
for words in ("how long until my timer ends", "how long until the timer is over", "how long until my alarm goes off", "how much time is left on the timer", "how long until my timer"):
    assert tools.quick_reply(words) == ("", [{"type": "reminders", "do": "left"}]), (words, tools.quick_reply(words))
assert tools.quick_reply("how long until my pasta timer is finished") == ("", [{"type": "reminders", "do": "left", "what": "pasta"}])
print("days until: ok")
