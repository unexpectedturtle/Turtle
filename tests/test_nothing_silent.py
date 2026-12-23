"""Turtle never leaves something out without saying so: a full day, many reminders, a full list of notes."""
import isolate  # noqa: F401  (first: throwaway data folder)
import datetime as dt
import time

import agenda
import briefing
import config
import extras
import tools

day = dt.date.today() + dt.timedelta(days=3)
for hour in range(8, 19):                                   # eleven things on one day
    agenda.add(f"Lesson {hour}", day, f"{hour:02d}:00")
said = agenda.read(day)
assert said.count("Lesson") == 8 and said.endswith("And 3 more."), said
assert "more" not in agenda.read(day + dt.timedelta(days=1))

# the morning briefing: four reminders are read, the others are counted
config.WEATHER_CITY = ""
reminders = tools.Reminders()
now = dt.datetime.now()
reminders.items = [{"text": f"Thing {n}", "due": now.replace(hour=23, minute=59, second=50 + n).timestamp()} for n in range(6)]
said = briefing.text(reminders)
assert said.count("Thing") == 4 and "and 2 more" in said, said
reminders.items = reminders.items[:4]
assert "more" not in briefing.text(reminders)
assert briefing.SKY[96] == briefing.SKY[99] == "stormy" and briefing.SKY[86] == "snowy" and briefing.SKY[66]

# a full list of notes: the oldest note is never thrown away behind your back
for n in range(extras.MAX_NOTES):
    assert extras.add_note(f"note {n}") == "Noted."
said = extras.add_note("one too many")
assert "full" in said and extras.notes()[0] == "Note 0" and len(extras.notes()) == extras.MAX_NOTES, said
extras.delete_notes(last_only=True)
assert extras.add_note("fits again") == "Noted." and extras.notes()[-1] == "Fits again"
print("nothing left out silently: ok")

# a time that doesn't exist is not a crash, at any hour of the day
assert tools._morning_or_evening("7:60", None, "reminder", False) == "7:60"
for words in ("Remind me I have a meeting at 7:60", "Remind me at 9:75 to eat"):
    tools.quick_reply(words)
assert "didn't catch" in tools.Reminders().add("eat", at="7:60")
print("times that don't exist: ok")

import spoken
for text, said in (("10 a.m.-12 p.m.", "10 AM to 12 PM."), ("Open 9 a.m. - 5 p.m. today", "Open 9 AM to 5 PM today"), ("It ends at 5 p.m. Bob comes.", "It ends at 5 PM. Bob comes.")):
    assert spoken.clean_for_speech(text) == said, spoken.clean_for_speech(text)
print("times from ... to: ok")

# a full calendar never drops something that is still to come, and a full memory says so
import agenda  # noqa: E402
import memory  # noqa: E402
now = dt.date.today()
for event in agenda.events():
    agenda.remove(event["text"])
agenda.MAX_EVENTS, memory.MAX_FACTS = 3, 2
for days in (9, 8):
    agenda.add(f"Exam {days}", now + dt.timedelta(days=days), "10:00")
agenda._save(agenda.events() + [{"text": "Old", "date": (now - dt.timedelta(days=5)).isoformat(), "time": "", "warn": 0}])
agenda.add("Exam 7", now + dt.timedelta(days=7), "10:00")                    # the past one makes room
assert sorted(e["text"] for e in agenda.events()) == ["Exam 7", "Exam 8", "Exam 9"], agenda.events()
said = agenda.add("Exam 6", now + dt.timedelta(days=6), "10:00")
assert "full" in said and len(agenda.events()) == 3, said
assert agenda.move("Exam 9", now + dt.timedelta(days=10)).startswith("Moved") and len(agenda.events()) == 3
memory.forget_all()
assert memory.add_fact("likes tea") and memory.add_fact("has a cat")
assert not memory.add_fact("plays chess") and memory.load()["facts"] == ["likes tea", "has a cat"]
said = tools.quick_reply("Remember that I play chess")
assert "full" in said[0], said
agenda.MAX_EVENTS, memory.MAX_FACTS = 500, 2000

# a website with more than two problems: you hear that there are more
import webcheck  # noqa: E402
found = {"site": "example.com", "problems": ["The certificate is not trusted: expired.", "HTTP does not redirect to HTTPS.", "Old encryption: TLSv1."], "controls": []}
assert "And 1 more problem" in webcheck.summary(found), webcheck.summary(found)
assert "more problem" not in webcheck.summary({**found, "problems": found["problems"][:2]})
print("website problems: ok")
