"""Nothing can be saved (a full disk, a file held by a backup program): alarms still ring, and every question gets an answer."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import json
import time
import types

import agenda
import brain
import config
import diary
import habits
import listener
import main
import memory
import missed
import proactive
import store
import todo
import tools
import voice


class Window:
    def emit(self, *args): pass
    def __getattr__(self, name): return self


voice.play_chime = lambda kind="wake": None
said = []
turtle = main.Assistant(Window())
turtle.running, turtle.reminders = True, tools.Reminders()
turtle.brain = brain.Brain(turtle.reminders)
turtle.mic = types.SimpleNamespace(clear=lambda: None, read=lambda timeout=0: None)
turtle.voice = types.SimpleNamespace(stopped=False, closed=False, speaking=False, speak=lambda text, on_level=None: said.append(text),
                                     ring=lambda on_level=None: said.append("RING"))
soon = dt.datetime.now() + dt.timedelta(minutes=10)
store.write_json(agenda._file(), [{"text": "Dentist", "date": f"{soon:%Y-%m-%d}", "time": f"{soon:%H:%M}", "warn": time.time() - 1}])
todo.add("an old task")
real = store.write_json


def full(*args):
    raise OSError(28, "No space left on device")


store.write_json = full

# ------------------------------------------------------------------ whatever comes due is said, and a daily alarm comes again
for item, expected in (({"text": "Wake up! It's your alarm"}, "RING"), ({"text": "Wake up! It's your alarm", "repeat": "daily", "clock": "07:00"}, "RING"),
                       ({"text": "call mom"}, "Reminder: call mom"), ({"text": "Focus time is over", "focus": 25}, "Reminder: Focus time is over"),
                       ({"text": "Pomodoro focus", "pomodoro": {"round": 1, "work": 25, "phase": "focus"}}, "Reminder: Round 1 is done. Take a 5 minute break.")):
    said.clear()
    turtle.reminders.items = [{**item, "due": time.time() - 1}]
    turtle.ring_all(turtle.reminders.pop_due())
    assert said[:1] == [expected], (item, said)
    assert len(turtle.reminders.items) == ("repeat" in item or "pomodoro" in item), turtle.reminders.items

# ------------------------------------------------------------------ the calendar: said once, not every ten seconds
assert len(agenda.pop_soon()) == 1 and agenda.pop_soon() == []
later = dt.datetime.now().replace(hour=12) + dt.timedelta(days=10)
assert proactive.nudge(later) is None                             # a tip can wait, but it must not stop the listening

# ------------------------------------------------------------------ every question is answered; what isn't kept is said
turtle.reminders.items = []
config.GREET_ON_WAKE, config.FOLLOW_UPS_NEED_NAME, config.MAX_FOLLOW_UPS = False, False, 9
turtle.is_my_voice = lambda audio, follow_up=False: True
turtle.transcriber = types.SimpleNamespace(transcribe=lambda audio, prompt=None: audio)
for words, expected in (("what time is it", "It's"), ("remind me to stretch in 5 minutes", "couldn't save"), ("take a note buy milk", "Sorry"),
                        ("add milk to my to-do list", "Sorry"), ("my name is Sam", "Sorry"), ("start a pomodoro", "Round 1")):
    said.clear()
    steps = [words, None]
    listener.record_utterance = lambda mic, **options: steps.pop(0) if steps else None
    turtle.conversation()
    assert len(said) == 1 and expected in said[0], (words, said)
    said.clear()
    turtle.run_command(words)                                     # the same from the menu
    assert len(said) == 1 and expected in said[0], (words, said)
# ------------------------------------------------------------------ "forget everything" keeps its promise: deleting needs no room
store.write_json = real
memory.add_fact("lives in Bergen"), memory.set_name("Sam"), diary.keep("where do I live", "In Bergen."), missed.note("tea"), habits.note([{"type": "news"}])
store.write_json = full
assert "forgot" in " ".join(tools.quick_reply("forget everything about me")[:1]).lower()
assert memory.load()["facts"] == [] and not memory.load()["name"] and not diary.latest(5) and not missed.load() and not habits.load()
assert not any(b"Bergen" in path.read_bytes() for path in config.DATA_DIR.rglob("*") if path.is_file())
store.write_json = real

# ------------------------------------------------------------------ one damaged entry in the file doesn't take the others with it
good = {"text": "tea", "due": time.time() - 1}
config.REMINDERS_FILE.write_text(json.dumps([{"text": "Pomodoro focus", "due": time.time() - 1, "pomodoro": broken} for broken in (
    {"round": 1}, "x", None, {"round": "1", "work": 25, "phase": "focus"}, {"round": 1, "work": None, "phase": "focus"}, {"round": 1, "work": 25, "phase": 3})] + [good]), "utf-8")
assert [item["text"] for item in tools.Reminders(config.REMINDERS_FILE).pop_due()] == ["tea"]
print("full disk: ok")
