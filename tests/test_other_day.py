"""Another day for what you just made: "no, Friday next week", "a week later", "move my alarm to Monday next week".
Run: .venv/Scripts/python.exe tests/test_other_day.py"""
import isolate  # noqa: F401
import datetime as dt
import re

import agenda
import brain
import config
import tools

today = dt.date.today()
monday = today + dt.timedelta(days=7 - today.weekday())                    # of next week
tomorrow = today + dt.timedelta(days=1)


said = []


def talk(*lines):
    """The reminders and events that are left after saying these lines. The AI must not be needed."""
    reminders = tools.Reminders()
    reminders.items.clear()
    for event in agenda.events():
        agenda.remove("", only=event)
    turtle, asked = brain.Brain(reminders), []
    turtle.ask = lambda *_, **__: asked.append(1) or {"say": "", "actions": []}
    said[:] = [turtle.handle(line)[0] for line in lines]
    assert not asked, (lines, said)
    return [dt.datetime.fromtimestamp(r["due"]) for r in reminders.items] + [dt.datetime.fromisoformat(f"{e['date']}T{e['time'] or '00:00'}") for e in agenda.events()]


def at(day, hour, minute=0):
    return [dt.datetime(day.year, day.month, day.day, hour, minute)]


next_month = (today.replace(day=1) + dt.timedelta(days=32)).replace(day=28)
for first in ("remind me tomorrow at 9 am to call mom", "add dentist tomorrow at 9 am to my calendar"):
    for change, want in (("no, friday next week", at(monday + dt.timedelta(days=4), 9)), ("make it next week on friday", at(monday + dt.timedelta(days=4), 9)), ("move it to friday next week at 10 am", at(monday + dt.timedelta(days=4), 10)),
                         ("no, the 28th of next month", at(next_month, 9)), ("no, on the 28th of next month at 9 am", at(next_month, 9)), ("make it 5 may next year", at(dt.date(today.year + 1, 5, 5), 9)), ("no, a week from tomorrow", at(tomorrow + dt.timedelta(days=7), 9)),
                         ("a week later", at(tomorrow + dt.timedelta(days=7), 9)), ("a day later please", at(tomorrow + dt.timedelta(days=1), 9)), ("make it two days later", at(tomorrow + dt.timedelta(days=2), 9)),
                         ("push it back by a week", at(tomorrow + dt.timedelta(days=7), 9)), ("move it 3 days later", at(tomorrow + dt.timedelta(days=3), 9)), ("postpone it by two weeks", at(tomorrow + dt.timedelta(days=14), 9)),
                         ("make it an hour later", at(tomorrow, 10)), ("postpone it by ten minutes", at(tomorrow, 9, 10)), ("bring it forward by an hour", at(tomorrow, 8)), ("move it up by half an hour", at(tomorrow, 8, 30)), ("make it half an hour later", at(tomorrow, 9, 30)), ("an hour and a half later", at(tomorrow, 10, 30)), ("no, at 8 am", at(tomorrow, 8))):
        got = talk(first, change)
        assert got == want, (first, change, got, want)
    assert talk(first, "a week later", "a day earlier") == at(tomorrow + dt.timedelta(days=6), 9)
assert talk("remind me on friday next week at 9 am to call mom", "bring it forward by a day") == at(monday + dt.timedelta(days=3), 9)
for first in ("remind me tomorrow at 9 am to call mom", "add dentist tomorrow at 9 am to my calendar"):                       # that is in the past: nothing changes, and you hear why
    assert talk(first, "two days earlier") == at(tomorrow, 9) and re.search(r"past|passed", said[-1]), (first, said)
assert talk("set an alarm for 7 am tomorrow", "move my alarm to monday next week") == at(monday, 7)
assert talk("set an alarm for 7 am tomorrow", "move my alarm to friday next week at 8 am") == at(monday + dt.timedelta(days=4), 8)
assert talk("remind me tomorrow at 9 am to call mom", "move my reminder to the 28th of next month") == at(next_month, 9)

# ---- a timer has no days, and what repeats is not moved by a day
for first in ("set a timer for 10 minutes", "remind me every day at 9 am to drink water"):
    reminders = tools.Reminders()
    reminders.items.clear()
    turtle = brain.Brain(reminders)
    turtle.ask = lambda *_, **__: {"say": "(AI)", "actions": []}
    turtle.handle(first)
    before = [dict(r) for r in reminders.items]
    assert turtle.handle("a week later")[0] == "(AI)" and reminders.items == before, (first, reminders.items)
# a day that is over is no day for a reminder: it doesn't jump to today or tomorrow
over = tools.Reminders(config.DATA_DIR / "over.json")
over.items = []
over.add("call Mom", at="5 pm", day="tomorrow")
due, past = over.items[0]["due"], (dt.date.today() - dt.timedelta(days=3)).isoformat()
assert "past" in over.move("reminder", "", "", past) and over.items[0]["due"] == due

print("another day: ok")
