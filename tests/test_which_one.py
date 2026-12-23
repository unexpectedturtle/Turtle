"""Turtle asks "Tell me which one", and the next sentence may simply name it: "the 7 am one", "the second one", "both", "never mind"."""
import datetime as dt

import isolate  # noqa: F401  (throwaway data folder)
import agenda
import brain
import config
import followup
import tools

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
