"""Moving something in the calendar to another day or time, and "next week"."""
import isolate  # noqa: F401  (first: throwaway data folder)
import datetime as dt

import agenda
import brain
import tools

today = dt.date.today()
soon, later = today + dt.timedelta(days=2), today + dt.timedelta(days=5)


def does(words):
    quick = tools.quick_reply(words)
    return quick[1][0] if quick and quick[1] else None


def say(words):
    action = does(words)
    assert action and action["type"] == "calendar" and action["do"] == "move", (words, action)
    return agenda.run(action)


def kept():
    return [(e["text"], e["date"], e["time"]) for e in agenda.events()]


# nothing with that name: the AI looks at it, and alarms still go their own way
assert (does("Move my dentist appointment to Friday") or {}).get("type") != "calendar"
agenda.add("Dentist appointment", soon, "15:00")
agenda.add("Meeting with Bob", soon, "10:00")
day = f"{later:%A}"
said = say(f"Move my dentist appointment to {day}")                       # another day, the same time
assert said.startswith("Moved") and ("Dentist appointment", later.isoformat(), "15:00") in kept() and len(kept()) == 2, (said, kept())
assert say("Move the meeting with Bob to 5").startswith("Moved") and ("Meeting with Bob", soon.isoformat(), "17:00") in kept(), kept()
assert say("Reschedule my meeting to 11:30 am") and ("Meeting with Bob", soon.isoformat(), "11:30") in kept(), kept()
assert say(f"Change my meeting to {day} at 9 am") and ("Meeting with Bob", later.isoformat(), "09:00") in kept(), kept()
assert next(e for e in agenda.events() if e["text"] == "Meeting with Bob")["warn"] > 0            # it is announced again, at the new time

# two that fit: it asks, and changes nothing; the day you name decides
agenda.add("Meeting with Anna", soon, "12:00")
before = kept()
assert "Tell me which" in say("Move my meeting to 6 pm") and kept() == before
assert say("Move my meeting with Anna to 6 pm").startswith("Moved") and ("Meeting with Anna", soon.isoformat(), "18:00") in kept()

# a time that has passed, or a disk that is full: the old one stays
before = kept()
assert "Moved" not in agenda.run({"do": "move", "text": "Meeting with Anna", "date": (today - dt.timedelta(days=1)).isoformat(), "at": "10:00"}) and kept() == before
real = agenda.store.write_json
agenda.store.write_json = lambda *a: (_ for _ in ()).throw(OSError("full"))
try:
    agenda.run({"do": "move", "text": "Meeting with Anna", "date": later.isoformat(), "at": ""})
except OSError:
    pass
agenda.store.write_json = real
assert kept() == before

# only you, on the laptop, move things; the AI and the phone can't
move = {"type": "calendar", "do": "move", "text": "Meeting with Anna", "date": later.isoformat(), "at": ""}
assert not brain.allowed(move) and not brain.from_phone(move)
for words in ("Move my alarm to 8", "Move the reminder to 5", "Move the meeting", "Change my name to Bob", "How do I move my meeting to Friday"):
    assert (does(words) or {}).get("do") != "move" or does(words)["type"] == "reminders", (words, does(words))

# "next week" is Monday to Sunday, not the next seven days
monday = today + dt.timedelta(days=7 - today.weekday())
for event in agenda.events():
    agenda.remove(event["text"])
agenda.add("Exam in network basics", monday + dt.timedelta(days=6), "10:00")
agenda.add("Trip far away", monday + dt.timedelta(days=7), "10:00")
for words in ("What's on my calendar next week", "Show my calendar for next week", "What do I have next week"):
    said = agenda.run(does(words))
    assert "Exam" in said and "Trip" not in said and said.startswith("Next week"), (words, said)
assert does("What do I have this week")["span"] == "week"
print("moving events: ok")
