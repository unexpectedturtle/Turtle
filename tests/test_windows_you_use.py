"""The settings page, the widgets and the dashboard, used like a person would (drawn nowhere)."""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import isolate  # noqa: E402  (keeps your real data safe; must come first)

import subprocess
import time
import types

from PySide6.QtWidgets import QApplication, QCheckBox, QInputDialog, QPushButton

import config
import dashboard
import media
import memory
import settings
import settings_ui
import store
import todo
import tools
import widgets

app = QApplication([])
settings_ui.installed_ollama_models = lambda: ["gemma3:4b"]


def button(window, text):
    return next(b for b in window.findChildren(QPushButton) if b.text().strip().startswith(text))


# ------------------------------------------------------------------ settings: Save keeps what you changed by voice
page, saved, names = settings_ui.SettingsWindow(), [], []
page.saved.connect(saved.append), page.name_changed.connect(names.append)
memory.set_name("Alex")                                             # "my name is Alex", "hide the mascot", "talk slower"
settings.save({"SHOW_MASCOT": False, "SPEAKING_RATE": 1.2})
config.SHOW_MASCOT, config.SPEAKING_RATE = False, 1.2
page.open()
assert page.name.text() == "Alex"
page.save()
assert saved == [{}] and not names and memory.name() == "Alex" and "nothing changed" in page.status.text(), (saved, names)
config.SHOW_MASCOT = True                                           # by voice, while the page is open
greet = next(box for box in page.findChildren(QCheckBox) if box.text().startswith("Say hello"))
greet.setChecked(not greet.isChecked())
page.save()
assert saved[-1] == {"GREET_ON_WAKE": greet.isChecked()} and config.GREET_ON_WAKE == greet.isChecked() and config.SHOW_MASCOT is True
assert settings.load()["SPEAKING_RATE"] == 1.2 and settings.load()["GREET_ON_WAKE"] == greet.isChecked()
page.save()
assert saved[-1] == {}
page.name.setText("Sam"), page.save()
assert names == ["Sam"] and memory.name() == "Sam" and page.status.text() == "Saved."
real_name = memory.set_name


def in_use(name):
    raise PermissionError("in use")


memory.set_name = in_use                                  # another program holds the memory: the other changes still count, and it says so
page.name.setText("Tom"), page.save()
assert len(saved) and names == ["Sam"] and "name" in page.status.text() and page.shown_name == "Sam", (names, page.status.text())
memory.set_name = real_name
page.save()
assert names == ["Sam", "Tom"] and memory.name() == "Tom", names                 # Save again: now it works
page.name.setText("Sam"), page.save()
page.name.setText(""), page.save()
assert names == ["Sam", "Tom", "Sam", ""] and memory.name() == ""

page.fields["VOICE_MATCH"] = lambda: "nonsense"                     # a wrong value is refused, not saved
before = config.VOICE_MATCH
page.save()
assert "Couldn't save" in page.status.text() and config.VOICE_MATCH == before
page.reset_defaults()
assert settings.load() == {} and config.SPEAKING_RATE == settings.DEFAULTS["SPEAKING_RATE"] and "SPEAKING_RATE" in saved[-1]
memory.set_name("Alex"), memory.add_fact("likes owls"), page.forget()
assert memory.name() == "" and "owls" not in memory.describe() and "forgotten" in page.status.text()

# "Clear the log" clears the older ones too
for name in ("turtle.log", "turtle.log.1", "turtle.log.2", "turtle.logo.png", "telegram_log.txt"):
    (config.DATA_DIR / name).write_text("Heard: something private", "utf-8")
page.clear_log()
assert not (config.DATA_DIR / "telegram_log.txt").exists()          # what you wrote from the phone
assert sorted(p.name for p in config.DATA_DIR.glob("turtle.log*")) == ["turtle.log", "turtle.logo.png"]
assert (config.DATA_DIR / "turtle.log").read_text("utf-8") == "" and "cleared" in page.status.text()

opened, wanted = [], []
settings_ui.subprocess = types.SimpleNamespace(Popen=opened.append)
page.widget_requested.connect(wanted.append)
button(page, "Edit config.py").click(), button(page, "To-do").click(), button(page, "Clock").click()
assert opened[0][0] == "notepad" and wanted == ["todo", "clock"]
page.close_widget()
assert not page.isVisible()

# ------------------------------------------------------------------ widgets
manager = widgets.WidgetManager()
for kind in ("clock", "system", "music", "notion", "todo"):
    assert manager.create(kind), kind
assert manager.create("todo") and len(manager.widgets) == 5 and not manager.create("bomb")
clock, system, music, notion, tasks = manager.widgets
for widget in manager.widgets:
    assert not widget.grab().isNull()
assert time.strftime("%H:%M") in clock.time.text() or clock.time.text()
system.stats.snapshot = lambda: ({"cpu": 90.0, "gpu": None, "ram": 10.0}, {})
system.tick()
assert "90%" in system.rows["cpu"][1].text() and "0%" in system.rows["gpu"][1].text()

pressed = []
media.media_key = lambda name, times=1: pressed.append((name, times))
button(music, "Vol +").click(), button(music, "▶▶").click()
assert pressed == [("volume_up", 3), ("next", 1)]

tricks = []
tools.UI_HOOKS["trick"] = tricks.append
tasks.input.setText("  "), tasks.add()
assert not todo.tasks()
for number in range(10):
    tasks.input.setText(f"task {number} & more"), tasks.add()
assert tasks.rows.count() == tasks.SHOWN + 1 and tasks.rows.itemAt(8).widget().text() == "and 2 more"
# two changes within the same tick of the clock: the file's time is the same, the list is not
import os  # noqa: E402
same_time = lambda: os.utime(todo._file(), ns=(10 ** 18, 10 ** 18))
same_time(), tasks.refresh()
todo.add("one more"), same_time(), tasks.refresh()
assert tasks.rows.itemAt(8).widget().text() == "and 3 more", tasks.rows.itemAt(8).widget().text()
todo.remove("one more") if hasattr(todo, "remove") else todo.set_done("one more", True)
tasks.refresh()
tasks.rows.itemAt(0).widget().click()
assert tricks == ["celebrate"] and sum(t["done"] for t in todo.tasks()) == 1
todo.add("said out loud"), tasks.refresh()                          # your voice changes the list too
assert len(todo.tasks()) == 11

# Notion buttons: only real Notion links are kept and opened
for typed, kept in (("https://evil.example/notion.so/x", 0), ("notion://x", 0), ("https://www.notion.so/My-Page-123?v=1", 1)):
    answers = [(typed, True), ("My page", True)]
    QInputDialog.getText = lambda *args: answers.pop(0)
    notion.add_page()
    assert len(manager.data["notion_pages"]) == kept, typed
isolate.opened.clear()
button(notion, "My page").click()
for bad in ("https://evil.example/", "file:///C:/x.exe", "https://notion.so.evil.example/x"):
    notion.open_page(bad)
assert isolate.opened == [("startfile", "notion://www.notion.so/My-Page-123?v=1")]

# what you blocked yourself: a clear answer, and no error in the log
import logging

import apps
errors = []
watcher = logging.Handler(logging.ERROR)
watcher.emit = errors.append
logging.getLogger().addHandler(watcher)
apps._cache.update(apps={"steam": "Steam.App"}, time=time.time() + 9e6)
config.BLOCKED_SITES, config.BLOCKED_APPS = ["youtube.com"], ["Steam"]
for words, part in (("open youtube", "YouTube.com is on your blocked list"), ("open m.youtube.com", "blocked list"), ("search youtube for cats", "blocked list"), ("play some jazz on youtube", "blocked list"),
                    ("open steam", "steam is on your blocked list")):
    isolate.opened.clear()
    notes, _, replace = tools.run_actions(tools.quick_reply(words)[1], tools.Reminders())
    assert not isolate.opened and part.lower() in " ".join(notes).lower() and replace and "system tool" not in str(notes), (words, notes, isolate.opened)
assert not errors, [e.getMessage() for e in errors]
logging.getLogger().removeHandler(watcher)
config.BLOCKED_SITES, config.BLOCKED_APPS = [], []

# the lists in Settings take an address the way you would write it, and say in plain words what is wrong
page.open()
lines = {edit.placeholderText(): edit for edit in page.findChildren(settings_ui.QLineEdit)}
sites, blocked_apps, city = (next(edit for hint, edit in lines.items() if part in hint) for part in ("tiktok.com", "Steam", "London"))
sites.setText("https://www.TikTok.com/@me?x=1, YouTube, bbc.co.uk/news , www.Reddit.com")
page.save()
assert page.status.text() == "Saved." and config.BLOCKED_SITES == ["tiktok.com", "youtube.com", "bbc.co.uk", "reddit.com"], (page.status.text(), config.BLOCKED_SITES)
for edit, text, hint in ((sites, "my enemy", "tiktok.com"), (blocked_apps, "a;b", "app"), (city, "12345", "city")):
    before, old = edit.text(), dict(settings.load())
    edit.setText(text)
    page.save()
    assert hint in page.status.text() and "_" not in page.status.text() and settings.load() == old, page.status.text()
    edit.setText(before)
blocked_apps.setText("\u00dcmid, Steam")
page.save()
assert page.status.text() == "Saved." and config.BLOCKED_APPS == ["\u00dcmid", "Steam"], page.status.text()
real_write = store.write_json
store.write_json = lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device"))
sites.setText("")
page.save()
assert "couldn't be saved" in page.status.text() and config.BLOCKED_SITES, page.status.text()             # nothing pretends to be saved
store.write_json = real_write
page.save()
assert config.BLOCKED_SITES == []
blocked_apps.setText("")
page.save()

# the microphone is remembered by its name: its number changes when something is plugged in
import sys as system
names = ["Laptop mic", "USB mic"]
system.modules["sounddevice"] = types.SimpleNamespace(default=types.SimpleNamespace(hostapi=0), query_devices=lambda: [{"name": n, "max_input_channels": 1, "hostapi": 0} for n in names])
page.close_widget(), page.open()
mics = next(box for box in page.findChildren(settings_ui.QComboBox) if box.itemText(0) == "Windows default")
mics.setCurrentIndex(2)
page.save()
assert config.MIC_NAME == "USB mic" and settings.load()["MIC_NAME"] == "USB mic" and config.MIC_DEVICE == 1
names.insert(0, "Headset")
page.close_widget(), page.open()
mics = next(box for box in page.findChildren(settings_ui.QComboBox) if box.itemText(0) == "Windows default")
assert mics.currentText().endswith("USB mic"), mics.currentText()
mics.setCurrentIndex(0)
page.save()
assert config.MIC_NAME == "" and config.MIC_DEVICE is None
page.close_widget()
del system.modules["sounddevice"]

# they come back after a restart, and closing one forgets it
clock.move(70, 80), clock.moved.emit()
again = widgets.WidgetManager()
again.restore()
assert sorted(w.kind for w in again.widgets) == ["clock", "music", "notion", "system", "todo"]
assert (again.widgets[0].x(), again.widgets[0].y()) == (70, 80) and again.data["notion_pages"][0]["name"] == "My page"
again.close("clock")
assert "clock" not in [w["kind"] for w in widgets.WidgetManager().data["open"]]
again.close(), manager.close()
assert not again.widgets and not manager.widgets

# the little chat: Claude first, then the offline AI, then an honest sentence
runs = []


def run(command, input="", **options):
    runs.append((command, input, options))
    return result


import requests  # noqa: E402

widgets.subprocess = types.SimpleNamespace(run=run, CREATE_NO_WINDOW=0)
config.CLAUDE_EXE = "claude"
result = types.SimpleNamespace(returncode=0, stdout="An owl.\n")
assert widgets.ask_claude_plain("what is it") == "An owl." and runs[0][1] == "what is it" and "what is it" not in runs[0][0]
# safe mode (set through the environment, not a flag an older Claude Code would reject) keeps plugins and memory notes out; the rest of the environment stays
assert runs[0][2]["env"]["CLAUDE_CODE_SAFE_MODE"] == "1" and "--safe-mode" not in runs[0][0]
assert runs[0][2]["env"]["PATH"] == os.environ["PATH"]
result = types.SimpleNamespace(returncode=1, stdout="Not logged in")
requests.post = lambda *a, **k: types.SimpleNamespace(json=lambda: {"message": {"content": " A bird. "}})
assert widgets.ask_claude_plain("what is it").startswith("A bird.\n\n(offline AI")
requests.post = lambda *a, **k: 1 / 0
assert widgets.ask_claude_plain("what is it").startswith("Sorry, no AI")

# ------------------------------------------------------------------ the dashboard draws whatever the numbers are
board = dashboard.Dashboard()
history = board.stats.snapshot()[1]
for data in ({}, {"cpu": 99, "ram": 95, "gpu": None, "gpu_temp": 90, "disk": 96, "battery": 5, "plugged": False, "top": [("a very long program name indeed", 0.0)]},
             {"battery": 100, "plugged": True, "top": []}):
    for day in ({}, {"todo": [], "line": [], "weather": "", "week": [], "online": False, "talks": 1},
                {"todo": ["x" * 300] * 9, "line": [("00:00", "early"), ("23:59", "late " * 50)] * 6, "weather": "Sunny " * 90, "online": True,
                 "week": [(d, 9999) for d in "MTWTFSS"], "talks": 5000, "last": "hello " * 90}):
        board.stats.snapshot = lambda: (data, history)
        board.day.snapshot = lambda: day
        assert not board.grab().isNull()
print("windows you use: ok", flush=True)
os._exit(0)
