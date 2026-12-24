""""Cancel it" and "make it 8" right after something was made: only that one changes, and the AI can never clear all reminders because of it."""
import datetime as dt
import json
import time

import isolate  # noqa: F401  (throwaway data folder)
import agenda
import brain
import config
import extras
import followup
import store
import todo
import tools

asked = []


def talk(*said, ai=None, remote=False):
    """A fresh Turtle with one old alarm and one old reminder. Gives back (last answer, brain, what is new in its reminders)."""
    reminders = tools.Reminders()
    reminders.items = []
    reminders.add("Wake up! It's your alarm", at="6:15 am", repeat="weekdays")
    reminders.add("feed the owl", at="9 pm", day="tomorrow")
    old = [dict(r) for r in reminders.items]
    b = brain.Brain(reminders)
    b.remote = remote
    b.ask = lambda prompt, *a, **k: asked.append(prompt) or {"say": "Okay, cancelled.", "actions": json.loads(ai or "[]")}
    asked.clear()
    for s in said:
        answer = b.handle(s)[0]
    assert [r for r in old if r in reminders.items] == old or ai == "all", ("an old one is gone", said, reminders.items)
    return answer, b, [r for r in reminders.items if r not in old]


CLEAR = '[{"type": "clear_reminders"}]'
# cancelling: only the new one, without the AI
for first in ("Set a timer for 5 minutes.", "Set an alarm for 7 am.", "Remind me at 6 pm tomorrow to call Bob.", "Start a pomodoro."):
    for then in ("Cancel it.", "No, cancel that.", "Delete it, please.", "Undo that.", "Actually, cancel it.", "Turtle, remove that one.", "Can you cancel it?", "undo", "cancel"):
        answer, b, new = talk(first, then, ai=CLEAR)
        assert not new and not asked and "ancelled" in answer, (first, then, answer, new)
extras.add_note("old note"), todo.add("old task"), agenda.add("Old exam", dt.date.today() + dt.timedelta(days=3), "10:00")
for first in ("Take a note: the car is red.", "Add milk to my to-do list.", "Add dentist to my calendar tomorrow at 3 pm."):
    answer, b, new = talk(first, "Undo that.", ai=CLEAR)
    assert not asked and (extras.notes(), todo.open_tasks(), [e["text"] for e in agenda.events()]) == (["Old note"], ["Old task"], ["Old exam"]), (first, answer)
# "it" is only what was made just now
answer, b, new = talk("Set a timer for 5 minutes.", "What time is it?", "Cancel it.", ai=CLEAR)
assert len(new) == 1 and asked and "Which one" in answer, (answer, new)
answer, b, new = talk("Set a timer for 5 minutes.", "Thanks.", "Cancel it.")
assert not new and not asked
answer, b, new = talk("Set a timer for 5 minutes.", "Cancel it.", "Cancel it.", ai=CLEAR)
assert not new and "Which one" in answer, answer
# two at once
answer, b, new = talk("Set a timer for 5 minutes and remind me at 6 pm tomorrow to call Bob.", "Cancel it.", ai=CLEAR)
assert len(new) == 2 and not asked and "both" in answer, answer
for then in ("Cancel both.", "Cancel them.", "Undo that, both of them."):
    answer, b, new = talk("Set a timer for 5 minutes and remind me at 6 pm tomorrow to call Bob.", then, ai=CLEAR)
    assert not new and not asked, (then, answer, new)
# the AI may clear only what you spoke of: one is not all, and alarms are not reminders
OWL, ALARM = "feed the owl", "Wake up! It's your alarm"
for said, left in (("Get rid of this thing", {OWL, ALARM}), ("Kill that one from before", {OWL, ALARM}), ("I would like every single reminder wiped", {ALARM}), ("wipe all of my alarms", {OWL}), ("wipe everything", set())):
    reminders = tools.Reminders()
    reminders.items = []
    reminders.add(OWL, at="9 pm", day="tomorrow"), reminders.add(ALARM, at="7 am", day="tomorrow")
    b = brain.Brain(reminders)
    b.ask = lambda *a, **k: {"say": "Okay, cancelled.", "actions": json.loads(CLEAR)}
    answer = b.handle(said)[0]
    assert {r["text"] for r in reminders.items} == left and ("Which one" in answer) == (len(left) == 2), (said, answer, reminders.items)


# changing: the same one at another time
def at(new):
    assert len(new) == 1, new
    return f"{dt.datetime.fromtimestamp(new[0]['due']):%H:%M}"


for first, then, clock in (("Set an alarm for 7 am.", "Make it 8.", "08:00"), ("Set an alarm for 7 am.", "No, at 8.", "08:00"), ("Set an alarm for 7 am.", "Sorry, I meant 7:30.", "07:30"), ("Set an alarm for 7 am.", "Change it to 9 pm.", "21:00"),
                           ("Set an alarm for 7 am.", "Actually make that half past six.", "06:30"), ("Set an alarm for 7 am.", "Move it to Saturday.", "07:00"), ("Set an alarm for 7 am.", "Make it Saturday at 9.", "09:00"),
                           ("Set an alarm for 7 am.", "Make it ten minutes later.", "07:10"), ("Set an alarm for 7 am tomorrow.", "make it an hour earlier", "06:00"), ("Remind me tomorrow at 6 pm to call Bob.", "Make it 7.", "19:00"),
                           ("Remind me tomorrow at 6 pm to call Bob.", "No, at eight.", "20:00"), ("Set an alarm for 7 am every day.", "Make it 8.", "08:00")):
    answer, b, new = talk(first, then, ai='[{"type": "set_reminder", "text": "Wake up!", "at": "03:00"}]')
    assert at(new) == clock and not asked and ("call Bob" in new[0]["text"]) == ("Bob" in first), (first, then, answer, new)
    if "Saturday" in then:
        assert dt.datetime.fromtimestamp(new[0]["due"]).weekday() == 5
    if "every day" in first:
        assert new[0]["repeat"] == "daily" and new[0]["clock"] == clock
for then, minutes in (("Make it 10 minutes.", 10), ("Make it 10.", 10), ("No, ten minutes.", 10), ("Sorry, I meant 15 minutes.", 15), ("Make it two minutes longer.", 7), ("Make it 1 minute shorter.", 4), ("Change it to an hour.", 60)):
    answer, b, new = talk("Set a timer for 5 minutes.", then)
    assert len(new) == 1 and abs(new[0]["due"] - time.time() - minutes * 60) < 3 and not asked, (then, answer, new)
answer, b, new = talk("Set a timer for 5 minutes.", "Make it 10 minutes.", "Make it 20 minutes.", "Cancel it.")          # it stays "it"
assert not new and not asked, answer
for then, day, clock in (("Move it to 4 pm.", 1, "16:00"), ("Make it 5.", 1, "17:00"), ("No, the day after tomorrow.", 2, "15:00"), ("Change it to the day after tomorrow at 11 am.", 2, "11:00")):
    answer, b, new = talk("Add dentist to my calendar tomorrow at 3 pm.", then)
    event = next(e for e in agenda.events() if e["text"] == "Dentist")
    assert (event["date"], event["time"]) == ((dt.date.today() + dt.timedelta(days=day)).isoformat(), clock) and not asked, (then, answer, event)
    agenda.remove("dentist")
# a named kind must be that kind
extras.add_note("the older note")
answer, b, new = talk("Add milk to my to-do list.", "Delete the last note.")
assert "Milk" in todo.open_tasks() and "The older note" not in extras.notes(), answer
answer, b, new = talk("Set a timer for 5 minutes.", "Cancel that alarm.", ai=CLEAR)
assert len(new) == 1 and not asked and "just" in answer, answer           # there is a daily alarm too: ask, never guess
for first, then in (("Set a timer for 5 minutes.", "Cancel that timer."), ("Set an alarm for 7 am.", "Delete this alarm."), ("Remind me tomorrow at 6 pm to call Bob.", "Cancel that reminder.")):
    answer, b, new = talk(first, then)
    assert not new and not asked, (first, then, answer)
todo.remove("milk")
# found by the review
for first, then in (("Set an alarm for 7 am.", "Take that off my to-do list."), ("Set an alarm for 7 am.", "Delete that note."), ("Set an alarm for 7 am.", "Cancel all of them."), ("Set a timer for 10 minutes.", "Wait a minute."),
                    ("Set a timer for 10 minutes.", "Wait a second."), ("Set an alarm for 7 am.", "Clear it, I don't need it any more."), ("Set an alarm for 7 am.", "Cancel it, that's all.")):
    answer, b, new = talk(first, then, ai=CLEAR if "all of" not in then else None)
    assert len(new) == 1 and (at(new) == "07:00" if "alarm" in first else new[0]["due"] - time.time() > 590), (first, then, answer)
answer, b, new = talk("Set a timer for 2 hours.", "Make it 3.")
assert abs(new[0]["due"] - time.time() - 3 * 3600) < 5, answer
christmas = dt.date.today() + dt.timedelta(days=9)
for then, day, clock in ((f"Move it to the {christmas.day}th at 8.", christmas, "08:00"), (f"Make it {christmas:%B} {christmas.day} at 8.", christmas, "08:00"), (f"Move it to {christmas:%b} {christmas.day}.", christmas, "07:00"), ("Make it May ninth at 8.", None, "08:00")):
    then = then.replace("1th", "1st").replace("2th", "2nd").replace("3th", "3rd")
    answer, b, new = talk("Set an alarm for 7 am.", then)
    ring = dt.datetime.fromtimestamp(new[0]["due"])
    assert at(new) == clock and (ring.date() == day if day else (ring.month, ring.day) == (5, 9)) and not asked, (then, answer, ring)
answer, b, new = talk("Set an alarm for 7 am.", "Make it midnight.")
assert at(new) == "00:00", answer
real = dt.datetime
class Ten(real):                                       # it is ten in the morning
    @classmethod
    def now(cls, tz=None):
        return cls.combine(real.now().date(), dt.time(10))
tools.dt.datetime, ticking = Ten, time.time
time.time = lambda: Ten.now().timestamp()
for first, then, days, clock in (("Set an alarm for 7 am.", "No, at 9 pm.", 0, "21:00"), ("Set an alarm for 7 am.", "No, at 8.", 1, "08:00"), ("Set an alarm for 7 am tomorrow.", "No, at 9 pm.", 1, "21:00"), ("Remind me at 6 pm to call Bob.", "Make it 9 am.", 1, "09:00")):
    answer, b, new = talk(first, then)
    assert at(new) == clock and (real.fromtimestamp(new[0]["due"]).date() - real.now().date()).days == days, (first, then, answer)
tools.dt.datetime, time.time = real, ticking
answer, b, new = talk("Set an alarm for 7 am.", "Ten minutes later.")
assert at(new) == "07:10" and not asked
answer, b, new = talk("Remind me in 10 minutes to call Bob.", "Make it 20 minutes.")
assert abs(new[0]["due"] - time.time() - 1200) < 5 and not asked, answer
answer, b, new = talk("Add dentist to my calendar tomorrow at 3 pm.", "Make it an hour later.")
assert next(e for e in agenda.events() if e["text"] == "Dentist")["time"] == "16:00", answer
agenda.remove("dentist")
todo.add("Buy milk")
answer, b, new = talk("Add buy some milk to my to-do list.", "Undo that.")
assert "Buy milk" in todo.open_tasks() and "Buy some milk" not in todo.open_tasks(), (answer, todo.open_tasks())
todo.remove("buy milk")
kept = extras.notes()
answer, b, new = talk("Take a note: owls are blue. Take a note: cars are red.", "Cancel both.")
assert extras.notes() == kept, (answer, extras.notes())
tools.run_actions, run = lambda actions, reminders: ([], True, False) if actions and actions[0]["type"] == "play_music" else run(actions, reminders), tools.run_actions
answer, b, new = talk("Set an alarm for 7 am.", "Play Despacito.", "No, cancel that.")
assert len(new) == 1, answer
tools.run_actions = run
# found by the second review
for first, then, clock in (("Set an alarm for 9 pm.", "Change it to 10 am.", "10:00"), ("Remind me at 6 pm to call Bob.", "Make it 10 am.", "10:00"), ("Set an alarm for 5 am.", "Make it noon.", "12:00"), ("Set an alarm for 9 am.", "Make it 11:30 pm.", "23:30"),
                           ("Set an alarm for 9 pm.", "Make it 12.", "00:00"), ("Set an alarm for 10 am.", "Make it 12.", "12:00"), ("Set an alarm for 9 am.", "Make it 3.", "15:00"), ("Set an alarm for 9 am tomorrow.", "Make it 3.", "15:00"), ("Set an alarm for 6 am.", "Make it 12.", "12:00"), ("Set an alarm for 10 am.", "Make it 12:15 am.", "00:15")):
    answer, b, new = talk(first, then)
    assert at(new) == clock and not asked, (first, then, answer)
for first, then, minutes in (("Set a timer for 60 minutes.", "Make it 45.", 45), ("Set a timer for 90 seconds.", "Make it 45.", 0.75), ("Remind me in 10 minutes to call Bob.", "Make it 15.", 15), ("Set a timer for 5 minutes.", "Sorry, I meant one minute.", 1),
                             ("Set a timer for one hour.", "Make it two.", 120), ("Set a timer for ten.", "Make it 12.", 12), ("Set a timer for 5 minutes.", "No, one hour.", 60), ("Set a timer for 1 hour and 30 minutes.", "Make it 45 minutes.", 45)):
    answer, b, new = talk(first, then)
    assert len(new) == 1 and abs(new[0]["due"] - time.time() - minutes * 60) < 4 and not asked, (first, then, answer)
answer, b, new = talk("Set a timer for 5 minutes.", "Change it to two hours.", "Make it 3.")
assert abs(new[0]["due"] - time.time() - 3 * 3600) < 4, answer
answer, b, new = talk("Set a timer for 20 minutes.", "Remind me at 6 pm tomorrow to call Bob.", "Cancel that timer.")
assert len(new) == 2 and "just" in answer, (answer, new)
answer, b, new = talk("Set a timer for 20 minutes.", "Remind me at 6 pm tomorrow to call Bob.", "Cancel that timer.", "Cancel it.")
assert [r["text"] for r in new] == ["Your timer is done"], (answer, new)
# a saved list that is read in later is not new
reminders = tools.Reminders()
reminders.items, reminders.unread, reminders.next_look = [], True, 0
assert followup.look([{"type": "set_reminder"}], reminders) is None
# the list can be read but not saved: "undo that" can be said again
b = brain.Brain(tools.Reminders())
b.ask = lambda *a, **k: {"say": "x", "actions": []}
b.handle("Take a note: the fox is late.")
write = store.write_json
def full(path, data, *a, **k):
    store._in_use(path)
    raise PermissionError("held")
store.write_json = full
assert "nother program" in b.handle("Undo that.")[0]
store.write_json = write
assert "gone" in b.handle("Undo that.")[0] and "The fox is late" not in extras.notes()
# a list that another program holds: the answer is about the right thing, and nothing old counts as new
holding = {"on": False}
read = store.read_json
def busy(path, kind, *a, **k):
    if holding["on"] and path.name == holding["on"]:
        store._in_use(path)
        return kind()
    return read(path, kind, *a, **k)
store.read_json = busy
answer, b, new = talk("Set an alarm for 7 am.")
holding["on"] = "todo.json"
assert "7:10" in b.handle("Make it ten minutes later.")[0]
holding["on"] = False
extras.add_note("fresh")
b.handle("Take a note: the owl is late.")
holding["on"] = "notes.json"
assert "nother program" in b.handle("Undo that.")[0]
holding["on"] = False
assert "gone" in b.handle("Undo that.")[0] and "The owl is late" not in extras.notes()
store.read_json = read
long = time.time()
for words in ("turtle " * 40 + "x", "no " * 60 + "x", "cancel it " * 40, "make it " + "one " * 60, "no wait sorry " * 30):
    followup.answer(words, followup.Made([("reminder", {"text": "Your timer is done", "due": time.time() + 99})]), tools.Reminders())
assert time.time() - long < 2, time.time() - long
# other wishes that only look like it
for then in ("Make it louder.", "Make it a good day.", "Cancel it at the end of the month and buy a new one.", "No, I like owls.", "Make it 8 people.", "Make it 8 and call Bob.", "No, the blue one at 8."):
    answer, b, new = talk("Set an alarm for 7 am.", then)
    assert at(new) == "07:00", (then, answer)
answer, b, new = talk("Set an alarm for 7 am.", "Turn up the volume.", "Make it 30.")
assert at(new) == "07:00"
# the phone still can't cancel or move anything
answer, b, new = talk("Set an alarm for 7 am.", "Cancel it.", ai=CLEAR, remote=True)
assert len(new) == 1, answer
# a timer that has rung is no longer there
reminders = tools.Reminders()
b = brain.Brain(reminders)
b.ask = lambda *a, **k: {"say": "x", "actions": []}
b.handle("Set a timer for 5 minutes.")
reminders.items = []
assert "any more" in b.handle("Cancel it.")[0]
print("cancel it, make it: ok")

for words in ("How many tasks do I have?", "How many things are on my list?", "How many tasks are left on my to-do list?", "how many things do i have to do today", "How many tasks have I got left?"):
    assert tools.quick_reply(words) == ("", [{"type": "todo", "do": "read"}]), words
assert tools.quick_reply("How many people are on the list of presidents?") is None
# the AI says it did it, but did nothing: Turtle never repeats that
for said, claim, honest in (("Get rid of my alarm somehow", "Okay, I've cancelled your alarm.", False), ("Shift the gym thing a bit", "Done, I moved your gym event to five.", False), ("Put the owl reminder at nine instead", "Your reminder is now set for nine.", False),
                            ("Kill the timer thing", "Timer cancelled.", False), ("Wipe the third note", "I've deleted that note.", False), ("Did you set my alarm?", "Yes, I set your alarm for seven.", True), ("How do people set an alarm?", "Your alarm is set in the clock app.", True),
                            ("Can you check if my alarm is set?", "Yes, your alarm is set for seven.", True), ("Will my alarm ring tomorrow?", "Yes, your alarm is set for seven.", True), ("Really?", "Yes, I've cancelled your timer.", True),
                            ("Can you get rid of my alarm?", "Okay, I've cancelled your alarm.", False), ("Could you please push the exam?", "I've moved your exam event.", False), ("Tell me a story about a timer", "The timer was set, and the owl deleted the note.", True), ("Get rid of my alarm somehow", "Which alarm should I cancel?", True), ("Get rid of my alarm somehow", "I can't cancel your alarm myself.", True)):
    b = brain.Brain(tools.Reminders())
    b.ask = lambda *a, claim=claim, **k: {"say": claim, "actions": []}
    answer = b.handle(said)[0]
    assert (answer == claim) == honest, (said, claim, answer)
for fake in ({"type": "calendar", "do": "remove", "text": "x"}, {"type": "cancel_reminder"}, {"type": 5}):            # a job that doesn't exist, or isn't allowed
    b.ask = lambda *a, fake=fake, **k: {"say": "I've removed your meeting.", "actions": [fake]}
    assert "haven't" in b.handle("Kick the meeting out")[0], fake
b.ask = lambda *a, **k: {"say": "Okay, I set your alarm.", "actions": [{"type": "set_reminder", "text": "Wake up!", "at": "07:00"}]}
assert "7:00 AM" in b.handle("Get me up around seven somehow, use an alarm")[0]
print("no empty claims: ok")
