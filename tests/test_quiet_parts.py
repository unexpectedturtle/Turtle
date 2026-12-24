"""Parts with few tests: follow-ups across midnight, two events with one name, habits and history when
things go wrong, and the dashboard and widgets opened again and again."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import json
import sys
import threading

from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

import agenda
import brain
import briefing
import config
import dashboard
import habits
import missed
import store
import sysstats
import todo
import tools
import widgets


class Stats:                                             # the real one reads your processor and graphics card
    def __init__(self, *args, **kwargs): pass
    def start(self): pass
    def stop(self): pass
    def snapshot(self): return {}, {"cpu": [], "ram": [], "gpu": [], "down": []}


sysstats.SystemStats = Stats
brain.internet_available = lambda timeout=1.5: True
briefing.weather = lambda: ""
widgets.ask_claude_plain = lambda question: "no AI in a test"

reminders = tools.Reminders()
turtle = brain.Brain(reminders)


def say(words):
    return turtle.handle(words)[0]


def due(text):
    return next(dt.datetime.fromtimestamp(r["due"]) for r in reminders.items if r["text"] == text)


tomorrow = dt.date.today() + dt.timedelta(days=1)
after = tomorrow + dt.timedelta(days=1)

# "later" goes over midnight into the next day, for an event and for a reminder.
say("I have a party tomorrow at 11 pm")
say("make it 2 hours later")
assert [(e["date"], e["time"]) for e in agenda.events()] == [(after.isoformat(), "01:00")], agenda.events()
say("remind me tomorrow at 11:50 pm to sleep")
say("20 minutes later")
assert due("sleep") == dt.datetime.combine(after, dt.time(0, 10)), due("sleep")

# Two events with the same name: the one you point at goes, the other stays.
agenda._file().unlink()
say("I have a meeting tomorrow at 3")
say("I have a meeting tomorrow at 5")
say("what do I have tomorrow")
say("cancel the second one")
assert [e["time"] for e in agenda.events()] == ["15:00"], agenda.events()

# Habits and history: a damaged file, a full disk and two threads at once.
for junk in (b"", b"{", b"\xff\xfe\x00", b"null", b'[1, {"what": 5, "at": "x", "text": 3}]'):
    habits._file().write_bytes(junk), missed._file().write_bytes(junk)
    assert "haven't noticed" in habits.describe() and missed.describe().startswith("No alarms"), junk

habits._file().write_text(json.dumps([{"what": f"open app {n}", "at": __import__("time").time()} for n in range(1000)]))


def busy():
    for _ in range(20):
        habits.note([{"type": "play_music"}])
        missed.note("ə ş ø " * 500)


threads = [threading.Thread(target=busy) for _ in range(4)]
[t.start() for t in threads]
[t.join() for t in threads]
assert len(habits.load()) == habits.KEEP and sum(i["what"] == "play music" for i in habits.load()) == 80
assert len(missed.load()) == missed.KEEP and all(len(i["text"]) <= 200 for i in missed.load())

real = store.write_json


def full(*args):
    raise OSError(28, "No space left on device")


store.write_json = full
habits.note([{"type": "news"}]), missed.note("tea")           # neither may stop what you asked for
store.write_json = real

# The dashboard and every widget: open, close and open again.
board = dashboard.Dashboard(stats=Stats())
for _ in range(2):
    board.open()
    assert not board.grab().isNull() and board.timer.isActive()
    board.hide()
    assert not board.timer.isActive() and board.day._running is None

for n in range(30):
    todo.add(f"task {n} <img> 😀 " + "long " * 20)
manager = widgets.WidgetManager()
for _ in range(2):
    assert all(manager.create(kind) for kind in widgets.TYPES)
    assert not any(w.grab().isNull() for w in manager.widgets)
    manager.close()
    assert not manager.widgets and not widgets.WidgetManager().data["open"]
manager.create("todo"), manager.create("clock")
again = widgets.WidgetManager()
again.restore()
assert sorted(w.kind for w in again.widgets) == ["clock", "todo"]
again.close()
assert config.DATA_DIR.joinpath("widgets.json").exists()
print("Quiet parts: all good")
