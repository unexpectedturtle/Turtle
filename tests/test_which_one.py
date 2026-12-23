"""Turtle asks "Tell me which one", and the next sentence may simply name it: "the 7 am one", "the second one", "both", "never mind"."""
import datetime as dt

import isolate  # noqa: F401  (throwaway data folder)
import agenda
import brain
import config
import followup
import tools

tools.media.play_music = lambda query="", app="": f"Playing {query}."            # no search in the web, no waiting for Spotify
ALARM = "Wake up! It's your alarm"
SEVEN, EIGHT = ("7 am", ALARM), ("8 am", ALARM)


def talk(*said, have=(SEVEN, EIGHT), remote=False):
    """(the last answer, the clock times that are left with their words, how often the AI was asked)"""
    reminders, asked = tools.Reminders(config.DATA_DIR / "which.json"), []
    reminders.items = []
    for at, text in have:
        reminders.add(text, at=at, day="tomorrow")
    b = brain.Brain(reminders)
    b.remote = remote
    b.ask = lambda prompt, *a, **k: asked.append(prompt) or {"say": "Hm.", "actions": []}
    for s in said:
        answer = b.handle(s)[0]
    return answer, [f"{dt.datetime.fromtimestamp(r['due']):%H:%M} {r['text'].split()[-1]}" for r in reminders.items], len(asked)


# cancelling
for reply, left in (("the 7 am one", ["08:00 alarm"]), ("7 am", ["08:00 alarm"]), ("The one at 7.", ["08:00 alarm"]), ("seven", ["08:00 alarm"]), ("the first one", ["08:00 alarm"]), ("The second one, please.", ["07:00 alarm"]),
                    ("the last one", ["07:00 alarm"]), ("the later one", ["07:00 alarm"]), ("the earlier one", ["08:00 alarm"]), ("cancel the 8 am one", ["07:00 alarm"]), ("I mean the one at 8 am", ["07:00 alarm"]), ("both", []), ("Both of them.", []),
                    ("all of them", []), ("cancel them all", []), ("the alarm at 8", ["07:00 alarm"]), ("no, the 8 am one", ["07:00 alarm"])):
    answer, now, ai = talk("Cancel my alarm", reply)
    assert now == left and not ai and "ancelled" in answer, (reply, answer, now, ai)
assert "7:00 AM" in talk("Cancel my alarm", "the first one")[0]                      # says which one it was
for reply in ("never mind", "none", "neither", "No.", "none of them", "forget it"):
    answer, now, ai = talk("Cancel my alarm", reply)
    assert len(now) == 2 and not ai, (reply, answer, now)
# what is no answer goes its normal way, and nothing is cancelled
for reply in ("What time is it?", "Set an alarm for 9 am tomorrow", "Volume 30", "the 9 am one", "the third one", "What's the weather at 7?", "Play the first one by Queen", "I like the second one more than the others", "Tell me a joke", "call mom at 7"):
    answer, now, ai = talk("Cancel my alarm", reply)
    assert {"07:00 alarm", "08:00 alarm"} <= set(now), (reply, answer, now)
# only the very next sentence is an answer
assert len(talk("Cancel my alarm", "What time is it?", "the first one")[1]) == 2 and len(talk("the first one")[1]) == 2
# reminders by their words
MOM, BOB = ("5 pm", "call mom"), ("6 pm", "call bob")
for reply, left in (("the one about mom", ["18:00 bob"]), ("mom", ["18:00 bob"]), ("call bob", ["17:00 mom"]), ("the call mom one", ["18:00 bob"]), ("the 6 pm one", ["17:00 mom"]), ("both", [])):
    answer, now, ai = talk("Cancel my call reminder", reply, have=(MOM, BOB))
    assert now == left and not ai, (reply, answer, now, ai)
# moving: the new time is still the one you said first
for reply, left in (("the first one", ["08:00 alarm", "09:00 alarm"]), ("the 8 am one", ["07:00 alarm", "09:00 alarm"])):
    answer, now, ai = talk("Move my alarm to 9 am", reply)
    assert sorted(now) == left and not ai, (reply, answer, now)
answer, now, ai = talk("Move my alarm to 9 am", "both")
assert sorted(now) == ["07:00 alarm", "08:00 alarm"] and not ai and "one at a time" in answer, (answer, now)
# three of them: "both" is asked about, and the next answer still counts
three = (SEVEN, EIGHT, ("9 am", ALARM))
assert len(talk("Cancel my alarm", "both", have=three)[1]) == 3 and talk("Cancel my alarm", "both", "the third one", have=three)[1] == ["07:00 alarm", "08:00 alarm"]
assert talk("Cancel my alarm", "all three", have=three)[1] == [] and talk("Cancel my alarm", "the last two", have=three)[1] != []

# the calendar
today = dt.date.today()
day = [today + dt.timedelta(days=n) for n in (2, 4)]


def events(*said):
    for e in agenda.events():
        agenda.remove("", only=e)
    agenda.add("Dentist", day[0], "15:00")
    agenda.add("Dentist check", day[1], "10:00")
    return talk(*said)[0], [(e["text"], e["date"], e["time"]) for e in agenda.events()]


first, second = ("Dentist", day[0].isoformat(), "15:00"), ("Dentist check", day[1].isoformat(), "10:00")
for reply, left in ((f"the one on {day[0]:%A}", [second]), (f"{day[1]:%A}", [first]), ("the second one", [first]), ("the one at 3 pm", [second]), ("the check", [first]), ("both", []), ("never mind", [first, second]), ("What time is it?", [first, second])):
    answer, now = events("Remove dentist from my calendar", reply)
    assert now == left, (reply, answer, now)
answer, now = events("Move dentist to 4 pm", "the first one")
assert now == [("Dentist", day[0].isoformat(), "16:00"), second], (answer, now)
# "my dentist appointment" may be saved as "Dentist"
answer, now = events("Move my dentist appointment to 4 pm", "the first one")
assert now == [("Dentist", day[0].isoformat(), "16:00"), second], (answer, now)
for words in ("Cancel my dentist check appointment", "Delete the dentist check event"):
    assert events(words)[1] == [first], words
for words in ("Cancel my meeting", "Cancel my piano lesson", "Cancel my appointment with Anna"):
    assert len(events(words)[1]) == 2, words
# "Which day is ...?"
for reply, saved in (("tomorrow", (today + dt.timedelta(days=1), "")), ("tomorrow at 3 pm", (today + dt.timedelta(days=1), "15:00")), (f"on {day[0]:%A} at 10 am", (day[0], "10:00")), ("It's tomorrow.", (today + dt.timedelta(days=1), ""))):
    answer, now = events("Add piano lesson to my calendar", reply)
    assert [(d, t) for name, d, t in now if "iano" in name] == [(saved[0].isoformat(), saved[1])], (reply, answer, now)
for reply in ("What time is it?", "never mind", "Remind me tomorrow at 5 pm to call mom", "What's the weather tomorrow?"):
    assert len(events("Add piano lesson to my calendar", reply)[1]) == 2, reply
# too long ago is no answer any more; the phone names things itself
kept, followup.LONG_AGO = followup.LONG_AGO, -1
assert len(talk("Cancel my alarm", "the first one")[1]) == 2
followup.LONG_AGO = kept
assert len(talk("Cancel my alarm", "the first one", remote=True)[1]) == 2
print("which one: ok")


# timers are known by how long they are
def timers(*said, have=("Set a timer for 5 minutes", "Set a timer for 10 minutes")):
    reminders = tools.Reminders(config.DATA_DIR / "which.json")
    reminders.items = []
    b, asked = brain.Brain(reminders), []
    b.ask = lambda prompt, *a, **k: asked.append(prompt) or {"say": "Hm.", "actions": []}
    for s in (*have, *said):
        answer = b.handle(s)[0]
    now = dt.datetime.now().timestamp()
    return answer, [round((r["due"] - now) / 60) for r in reminders.items], len(asked)


for reply, left in (("the 10 minute one", [5]), ("the 5 minute timer", [10]), ("the ten minute one", [5]), ("10 minutes", [5]), ("the longer one", [5]), ("the shorter one", [10]), ("the first one", [10]), ("the 7 minute one", [5, 10])):
    answer, now, ai = timers("Cancel my timer", reply)
    assert now == left, (reply, answer, now)
for words, left in (("Cancel my 10 minute timer", [5]), ("Stop the five minute timer", [10]), ("Cancel the 7 minute timer", [5, 10]), ("Add 5 minutes to my 10 minute timer", [5, 15]), ("Take 2 minutes off the 10 minute timer", [5, 8]), ("Add 5 minutes to my timer", [5, 10])):
    answer, now, ai = timers(words)
    assert now == left and not ai, (words, answer, now)
assert timers("Add 5 minutes to my timer", "the longer one")[1] == [5, 15]
for words, left in (("How long is left on the 10 minute timer?", "10 minutes"), ("How long is left on my 5 minute timer?", "5 minutes")):
    assert left in timers(words)[0], (words, timers(words))

# the first of the things that were just read out
for ask, reply, left in (("What are my alarms?", "Cancel the first one", ["08:00 alarm"]), ("What are my reminders?", "Delete the last one", ["07:00 alarm"]), ("What are my alarms?", "Cancel the 8 am one", ["07:00 alarm"]), ("What are my alarms?", "Cancel both", []),
                         ("What are my alarms?", "the first one", ["07:00 alarm", "08:00 alarm"]), ("What are my alarms?", "both", ["07:00 alarm", "08:00 alarm"]), ("What are my alarms?", "Play the first one", ["07:00 alarm", "08:00 alarm"])):
    answer, now, ai = talk(ask, reply)
    assert now == left, (ask, reply, answer, now)

# what is missing is said afterwards
for reply, text in (("to call mom", "call mom"), ("To call Mom.", "call Mom"), ("It's to call mom", "call mom"), ("about the dentist", "the dentist"), ("that I have to call mom", "I have to call mom"), ("call mom", "Your reminder"), ("What time is it?", "Your reminder"), ("Thanks", "Your reminder")):
    reminders = tools.Reminders(config.DATA_DIR / "which.json")
    reminders.items = []
    b = brain.Brain(reminders)
    b.ask = lambda prompt, *a, **k: {"say": "Hm.", "actions": []}
    b.handle("Remind me tomorrow at 5 pm")
    answer = b.handle(reply)[0]
    assert [r["text"] for r in reminders.items] == [text], (reply, answer, reminders.items)
b.handle("Remind me tomorrow at 6 pm to swim")
b.handle("to call mom")
assert [r["text"] for r in reminders.items] == ["Your reminder", "swim"]
for reply, hour in (("at 3 pm", "15:00"), ("3 pm", "15:00"), ("At 10 am.", "10:00"), ("What time is it?", ""), ("at home", "")):
    for e in agenda.events():
        agenda.remove("", only=e)
    talk(f"Add dentist on {day[0]:%A}", reply)
    assert [(e["date"], e["time"]) for e in agenda.events()] == [(day[0].isoformat(), hour)], (reply, agenda.events())
print("what was missing: ok")


# "turn it off" and "stop it" right after a timer or an alarm was set
def after(*said, late=0, rang=False):
    reminders = tools.Reminders(config.DATA_DIR / "which.json")
    reminders.items = []
    reminders.add(ALARM, at="6:15 am", repeat="daily")
    b, asked = brain.Brain(reminders), []
    b.ask = lambda prompt, *a, **k: asked.append(prompt) or {"say": "Hm.", "actions": []}
    for s in said[:-1]:
        b.handle(s)
    if late and b.made:
        b.made.when -= late
    kept, tools._alarm_just_rang = tools._alarm_just_rang, lambda: rang
    answer = b.handle(said[-1])[0]
    tools._alarm_just_rang = kept
    return answer, len(reminders.items) - 1, len(asked)


for start in ("Set an alarm for 7 am tomorrow", "Set a timer for 5 minutes", "Start focus mode"):
    for words in ("Turn it off", "Stop it.", "Switch it off, please", "Turn that off", "End it"):
        answer, new, ai = after(start, words)
        assert new == 0 and "ancelled" in answer, (start, words, answer)
    for words in ("Stop", "Stop talking", "Thanks", "Turn off the music"):
        assert after(start, words)[1] == 1, (start, words)
    assert after(start, "Stop it", late=600)[1] == 1 and after(start, "Stop it", rang=True)[1] == 1, start      # that is about something else
answer, new, ai = after("Set a timer for 5 minutes", "Pause it")
assert new == 1 and "can't pause" in answer, answer
assert after("Remind me tomorrow at 5 pm to call mom", "Stop it")[1] == 1
# "it" in a reminder is something the AI knows
assert tools.quick_reply("Remind me about it at 2 pm") is None and tools.quick_reply("Remind me of that tomorrow at 9") is None


# the to-do list, the calendar and the notes, just read out
import extras
import todo


def lists(*said):
    todo.clear()
    for e in agenda.events():
        agenda.remove("", only=e)
    extras.delete_notes()
    for task in ("Milk", "Bread", "Call Bob"):
        todo.add(task)
    agenda.add("Lunch", today + dt.timedelta(days=1), "12:00")
    agenda.add("Dentist", today + dt.timedelta(days=1), "15:00")
    agenda.add("Gym", day[1], "10:00")
    for note in ("one", "two"):
        extras.add_note(note)
    answer = talk(*said)[0]
    return answer, todo.open_tasks(), [e["text"] for e in agenda.events()], [n["text"] if isinstance(n, dict) else n for n in extras.notes()]


LIST, TOMORROW, NOTES = "What's on my to-do list?", "What's on my calendar tomorrow?", "Read my notes"
for reply, left in (("Remove the first one", ["Bread", "Call Bob"]), ("The first one is done", ["Bread", "Call Bob"]), ("Delete the second one, please", ["Milk", "Call Bob"]), ("I did the last one", ["Milk", "Bread"]), ("Mark the second one as done", ["Milk", "Call Bob"]), ("Check off the third one", ["Milk", "Bread"]),
                    ("the first one", None), ("Remove the ninth one", None), ("Remove the fourth one", None), ("Play the first one", None), ("Cancel it", None)):
    answer, tasks, _, _ = lists(LIST, reply)
    assert tasks == (left or ["Milk", "Bread", "Call Bob"]), (reply, answer, tasks)
for reply, left in (("Cancel the first one", ["Dentist", "Gym"]), ("Cancel the dentist", ["Lunch", "Gym"]), ("Delete the one at 3 pm", ["Lunch", "Gym"]), ("the first one", None), ("Cancel it", None), ("What time is it?", None)):
    answer, _, plans, _ = lists(TOMORROW, reply)
    assert plans == (left or ["Lunch", "Dentist", "Gym"]), (reply, answer, plans)
answer, _, plans, _ = lists(f"What's on my calendar on {day[1]:%A}?", "Cancel it")
assert plans == ["Lunch", "Dentist"], (answer, plans)
answer, _, plans, _ = lists(f"What's on my calendar on {day[1]:%A}?", "Move it to 11 am")
assert [e["time"] for e in agenda.events()] == ["12:00", "15:00", "11:00"], (answer, agenda.events())
for reply, left in (("Delete the last one", ["One"]), ("the last one", None), ("Delete the first one", None)):
    answer, _, _, notes = lists(NOTES, reply)
    assert notes == (left or ["One", "Two"]), (reply, answer, notes)
print("read out before: ok")

# more ways to say the time, and a question that tells them apart
HALF = ("7:30 am", ALARM)
for reply, left in (("eight o'clock", ["07:30 alarm"]), ("seven thirty", ["08:00 alarm"]), ("half past seven", ["08:00 alarm"]), ("the 7:30 one", ["08:00 alarm"]), ("um, the first", ["08:00 alarm"])):
    assert talk("Cancel my alarm", reply, have=(HALF, EIGHT))[1] == left, (reply, talk("Cancel my alarm", reply, have=(HALF, EIGHT)))
reminders = tools.Reminders(config.DATA_DIR / "which.json")
reminders.items = []
for when in ("tomorrow", f"{day[1]:%A}"):
    reminders.add("call mom", at="5 pm", day=when)
said = reminders.cancel("reminder", "call mom")
assert "tomorrow" in said and f"{day[1]:%A}" in said, said
assert "ake up" not in talk("Cancel my alarm")[0] and "7 AM" in talk("Cancel my alarm")[0], talk("Cancel my alarm")
b.handle("Remind me tomorrow at 8 pm")
b.handle("about it")
assert "it" not in [r["text"] for r in b.reminders.items]
print("times in words: ok")

# what a review found: these are no answers, or not that answer
for reply in ("That's all", "No, that's all.", "that's it", "Is the first one at 7?", "Cancel it", "Cancel that", "Cancel that one", "Which one is the first one?", "Are both on?"):
    answer, now, ai = talk("Cancel my alarm", reply)
    assert now == ["07:00 alarm", "08:00 alarm"], (reply, answer, now)
CALL = ("6 am", "call mom")
for reply, left in (("Cancel the first alarm", ["06:00 mom", "08:00 alarm"]), ("Cancel the last timer", ["06:00 mom", "07:00 alarm", "08:00 alarm"]), ("Delete the last event", ["06:00 mom", "07:00 alarm", "08:00 alarm"]), ("Cancel the first one", ["07:00 alarm", "08:00 alarm"]), ("Cancel it", ["06:00 mom", "07:00 alarm", "08:00 alarm"]),
                    ("Cancel that one", ["06:00 mom", "07:00 alarm", "08:00 alarm"])):
    answer, now, ai = talk("What are my alarms?", reply, have=(CALL, SEVEN, EIGHT))
    assert now == left, (reply, answer, now)
answer, now, ai = talk("What are my reminders?", "Cancel it", have=(("5 pm", "call mom"), SEVEN))
assert len(now) == 2, (answer, now)
# both sevens were read out, not the eights
answer, now, ai = talk("Cancel my 7 and 8 alarms", "the first one", have=(SEVEN, ("7 pm", ALARM), EIGHT, ("8 pm", ALARM)))
assert {"08:00 alarm", "20:00 alarm"} <= set(now), (answer, now)
# timed modes stay when all are cancelled
reminders = tools.Reminders(config.DATA_DIR / "which.json")
reminders.items = []
reminders.add(ALARM, at="7 am", day="tomorrow")
reminders.add("call mom", at="8 am", day="tomorrow")
reminders.items.append({"text": "study mode", "due": reminders.items[0]["due"] + 60, "repeat": "daily", "clock": "07:01", "routine": "study"})
b = brain.Brain(reminders)
b.ask = lambda *a, **k: {"say": "Hm.", "actions": []}
b.handle("What are my reminders?")
answer = b.handle("Cancel all of them")[0]
assert [r["text"] for r in reminders.items] == ["study mode"] and "2" in answer, (answer, reminders.items)
# one that has changed meanwhile is not counted
reminders.items = []
for at in ("7 am", "8 am"):
    reminders.add(ALARM, at=at, day="tomorrow")
b.handle("Cancel my alarm")
reminders.items[0]["due"] += 86400
answer = b.handle("both")[0]
assert len(reminders.items) == 1 and "Cancelled 2" not in answer, answer
# a day, or a time that belongs to a wish of its own
for reply, texts in (("That is fine.", ["Your reminder"]), ("That was wrong", ["Your reminder"]), ("to 6 pm", ["Your reminder"]), ("No, to 6 pm", ["Your reminder"]), ("That I must call mom", ["I must call mom"]), ("that my show starts", ["my show starts"])):
    reminders.items = []
    b.handle("Remind me tomorrow at 5 pm")
    b.handle(reply)
    assert [r["text"] for r in reminders.items] == texts, (reply, reminders.items)
for reply in ("Tomorrow at 3 pm", f"{day[1]:%A}"):
    for e in agenda.events():
        agenda.remove("", only=e)
    answer = talk(f"Add dentist on {day[0]:%A}", reply)[0]
    assert [(e["date"], e["time"]) for e in agenda.events()] == [(day[0].isoformat(), "")], (reply, answer, agenda.events())
# "class" and "meeting" may be left out only when the rest is all there is
for saved, words, stays in (("Math exam", "Cancel my math class", True), ("Lunch with Anna", "Cancel my meeting with Anna", True), ("Anna's birthday", "Cancel my appointment with Anna", True), ("Math", "Cancel my math class", False), ("Dentist", "Cancel my dentist appointment", False), ("Anna", "Cancel my meeting with Anna", False)):
    for e in agenda.events():
        agenda.remove("", only=e)
    agenda.add(saved, day[0], "10:00")
    answer = talk(words)[0]
    assert bool(agenda.events()) == stays, (saved, words, answer)
answer, now, ai = timers("Cancel my timer", "Is the pasta done?", have=("Set a timer for 5 minutes", "Set a pasta timer for 10 minutes"))
assert now == [5, 10], (answer, now)
answer, now, ai = talk("Cancel my call reminder", "mom", have=(MOM, BOB, ("4 pm", "buy mom flowers")))
assert now == ["16:00 flowers", "18:00 bob"], (answer, now)
assert timers("Make it 15", "Cancel my 15 minute timer")[1] == [5], timers("Make it 15", "Cancel my 15 minute timer")
assert timers("Add 5 minutes to my 10 minute timer", "Cancel my 15 minute timer")[1] == [5]
for reply in ("Cancel my last alarm", "the first timer", "Delete the second task", "Cancel the last event"):
    answer, now, ai = talk("Cancel my call reminder", reply, have=(MOM, BOB, SEVEN, EIGHT))
    assert {"17:00 mom", "18:00 bob"} <= set(now), (reply, answer, now)
# the second round of the review
ONLY = f"What's on my calendar on {day[1]:%A}?"
for reply in ("Cancel.", "Remove it from my to-do list", "Take", "Cancel all of it from my notes"):
    assert lists(ONLY, reply)[2] == ["Lunch", "Dentist", "Gym"], (reply, lists(ONLY, reply))
assert lists(ONLY, "Remove it from my calendar")[2] == ["Lunch", "Dentist"]
for reply, left in (("The second one is done", ["Call Bob"]), ("Remove the third one", ["Bread"]), ("The first one is done", ["Bread", "Call Bob"])):
    lists("What time is it?")
    b.handle(LIST)
    todo.set_done("Milk")                                                  # ticked in the widget meanwhile
    answer = b.handle(reply)[0]
    assert todo.open_tasks() == left, (reply, answer, todo.open_tasks())
assert lists(LIST, "The 1st one is done")[1] == ["Bread", "Call Bob"]
for saved, words in (("Class with Anna", "Cancel my meeting with Anna"), ("Math class", "Cancel my math meeting")):
    for e in agenda.events():
        agenda.remove("", only=e)
    agenda.add(saved, day[0], "10:00")
    assert talk(words) and len(agenda.events()) == 1, (saved, words)
for reply in ("The 7 a.m. one.", "7 A.M.", "the one at 7 a.m."):
    assert talk("Cancel my alarm", reply)[1] == ["08:00 alarm"], reply
answer, _, plans, _ = lists(ONLY, "Move it to 4 p.m.")
assert "16:00" in [e["time"] for e in agenda.events()], answer
for reply in ("To do list.", "About what?", "To who?"):
    reminders.items = []
    b.handle("Remind me tomorrow at 5 pm")
    b.handle(reply)
    assert [r["text"] for r in reminders.items] == ["Your reminder"], (reply, reminders.items)
todo.clear()
for n in range(10):
    todo.add(f"Task number {n}x")
b.handle(LIST)
b.handle("Remove the last one")
assert len(todo.open_tasks()) == 10
todo.clear()
b.handle("What are my reminders?")
assert b.handle("That's all.")[1] is True                                  # it goes quiet, as always
b.handle("Set a timer for 10 minutes")
[r.update(due=r["due"] - 40, length=r["length"]) for r in reminders.items if "timer" in r["text"]]
b.made.items = [("reminder", dict(next(r for r in reminders.items if "timer" in r["text"])))]
b.handle("Make it 15")
b.handle("Cancel my 15 minute timer")
assert not [r for r in reminders.items if "timer" in r["text"]], reminders.items
b.handle("Set a timer for 1 minute")
reminders.items = []                                                       # it rang
assert "isn't there" not in b.handle("Stop it")[0]
print("no wrong answers: ok")
