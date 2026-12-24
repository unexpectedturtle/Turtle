"""The parts nobody had tried yet: odd input, damaged files, no internet, a full disk, two threads and
windows opened again and again. Nothing here starts a program, opens a camera or touches Windows."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import datetime as dt
import json
import subprocess
import sys
import threading
import time
import types
import wave

import numpy as np
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

import apps
import camera
import compat
import config
import laptop
import memory
import online
import proactive
import selfcheck
import settings
import settings_ui
import speaker
import startup
import store
import sysstats
import todo
import tools
import tutor
import widgets


def raises(kind, job, *args):
    try:
        job(*args)
    except kind:
        return True
    return False


# ------------------------------------------------------------------ no internet: the time limit holds
assert online.within(5, lambda a, b=1: a + b, 1, b=2) == 3
assert raises(KeyError, online.within, 5, {}.__getitem__, "x")
start = time.monotonic()
assert raises(TimeoutError, online.within, 0.1, time.sleep, 3) and time.monotonic() - start < 1.5

# ------------------------------------------------------------------ Smart App Control blocks a file
pauses, told = [], []


def blocked_import(name):
    if name == "missing":
        raise ModuleNotFoundError(name)
    raise OSError("blocked by policy")


real_importlib, real_pause = compat.importlib, compat.pause
compat.importlib, compat.pause = types.SimpleNamespace(import_module=blocked_import), pauses.append
assert compat.load_patiently(["missing", "one", "two"], told.append) == ["one", "two"]
assert told == ["one"] and pauses == list(compat.WAITS), "told once, and the waiting is not started again for the next one"
compat.importlib, compat.pause = real_importlib, real_pause


# ------------------------------------------------------------------ settings: two threads at once
def change(values):
    for _ in range(15):
        settings.save(values)


threads = [threading.Thread(target=change, args=(values,)) for values in
           ({"SPEAKING_VOLUME": 0.4}, {"BLOCKED_APPS": ["Steam"]}, {"SHOW_MASCOT": False})]
[t.start() for t in threads]
[t.join() for t in threads]
assert settings.load() == {"SPEAKING_VOLUME": 0.4, "BLOCKED_APPS": ["Steam"], "SHOW_MASCOT": False}, settings.load()
settings.reset()
assert settings.load() == {"BLOCKED_APPS": ["Steam"]}
settings.FILE.unlink()

# ------------------------------------------------------------------ the settings window
settings_ui.installed_ollama_models = lambda: [config.OLLAMA_MODEL]
settings_ui.installed_voices = lambda: ["en_GB-butler-kokoro", "en_GB-alan-medium"]
settings_ui.subprocess = types.SimpleNamespace(Popen=lambda *a, **k: None)        # no real Notepad
window = settings_ui.SettingsWindow()
for _ in range(30):
    window.open()
    window.close_widget()
window.open()
assert window.values() == window.shown

window.save()
assert "nothing changed" in window.status.text() and settings.load() == {}

# your voice changes something while the page is open: Save keeps it
settings.save({"SPEAKING_VOLUME": 0.3})
config.SPEAKING_VOLUME = 0.3
window.save()
assert config.SPEAKING_VOLUME == 0.3 and settings.load()["SPEAKING_VOLUME"] == 0.3

# every slider at both ends can be saved
for end in ("minimum", "maximum"):
    for slider in window.findChildren(settings_ui.Slider):
        slider.setValue(getattr(slider, end)())
    window.save()
    assert window.status.text() == "Saved.", (end, window.status.text())
    window._fill()

for name in ("Əli 😀", "x" * 60):
    window.name.setText(name)
    window.save()
    assert memory.name() and len(memory.name()) <= 40, (name, memory.name())


def disk_full(*args, **kwargs):
    raise OSError(28, "No space left on device")


real_write = store.write_json
window._fill()
greet = next(b for b in window.findChildren(settings_ui.QCheckBox) if "Say hello" in b.text())
greet.setChecked(not greet.isChecked())
before = config.GREET_ON_WAKE
store.write_json = disk_full
window.save()
assert "couldn't be saved" in window.status.text() and config.GREET_ON_WAKE == before
store.write_json = real_write
window.close_widget()
settings.reset()

# ------------------------------------------------------------------ widgets
sysstats.SystemStats.start = lambda self: None                  # no netstat, nvidia-smi or tasklist
manager = widgets.WidgetManager()
for junk in (b"", b"\xff\xfe\x00", b"[1]", b'{"open": [{"kind": "clock", "x": 1e999, "y": "a"}, {"kind": 5}], "notion_pages": 7}',
             b'{"open": [{"kind": "nothing", "x": 1, "y": 1}]}'):
    widgets.SAVE_FILE.write_bytes(junk)
    again = widgets.WidgetManager()
    again.restore()
    assert [w.kind for w in again.widgets] in ([], ["clock"]), junk
    again.close()
assert not manager.create("") and not manager.create("banana")

real_ask, real_post = widgets.ask_claude_plain, sys.modules["requests"].post
config.CLAUDE_EXE = ""                                          # never the real Claude
for body in ({}, {"message": {}}, {"message": {"content": None}}, {"error": "model not found"}):
    sys.modules["requests"].post = lambda *a, body=body, **k: types.SimpleNamespace(json=lambda: body)
    assert widgets.ask_claude_plain("hi").startswith("Sorry, no AI"), body
sys.modules["requests"].post = real_post

widgets.ask_claude_plain = lambda question: "<b>bold</b> & 😀\nnext"
chat = widgets.ClaudeWidget()
chat.input.setText("a <img src=x> & b")
chat.ask()
for _ in range(100):
    app.processEvents()
    if chat.input.isEnabled():
        break
    time.sleep(0.02)
text = chat.output.toPlainText()
assert "a <img src=x> & b" in text and "<b>bold</b> & 😀\nnext" in text and "Thinking" not in text, text
chat.close_widget()

chat = widgets.ClaudeWidget()
widgets.ask_claude_plain = lambda question: time.sleep(0.1) or "late"
chat.input.setText("closed while thinking")
chat.ask()
chat.close_widget()
app.processEvents()
time.sleep(0.3)
app.processEvents()
widgets.ask_claude_plain = real_ask

# ------------------------------------------------------------------ the voice check, with made-up voiceprints


def voice():
    made = speaker.VoiceID.__new__(speaker.VoiceID)
    made._voiceprint, made.look_again = None, 0.0
    made.session = types.SimpleNamespace(run=lambda outputs, feed: [np.ones((1, 256), np.float32)])
    return made


clip = np.random.default_rng(1).normal(0, 1000, 16000).astype(np.int16)
speaker.SAMPLES.mkdir(parents=True, exist_ok=True)
for number in range(speaker.ENOUGH):
    with wave.open(str(speaker.SAMPLES / f"{number}.wav"), "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(16000), out.writeframes(clip.tobytes())
(speaker.SAMPLES / "empty.wav").write_bytes(b"")
for junk in (b"", b"hello", b"\x93NUMPY\x01\x00"):              # a damaged voiceprint is made again from your recordings
    speaker.VOICEPRINT.write_bytes(junk)
    checker = voice()
    checker.load_voiceprint()
    assert checker.voiceprint is not None and checker.voiceprint.shape == (256,) and checker.is_owner(clip), junk
assert np.load(speaker.VOICEPRINT).shape == (256,)
assert speaker.fbank(np.zeros(0, np.int16)).shape == (1, 80) and np.isfinite(speaker.fbank(np.zeros(3, np.int16))).all()
assert voice().enroll([clip[:100]]) == 0

# ------------------------------------------------------------------ the camera's answers and pictures
for answer in (b"", b"\n", b"null\n", b"[]\n", b'{"ok":true,"size":0}\n', b'{"ok":true,"size":"3"}\nabc', b'{"ok":1,"size":3}\nabc',
               b'{"ok":false,"why":["x"]}\n', b"[" * 100000 + b"\n", b'{"ok":true,"size":9}\nabc', b"\xff\xfe\nabc"):
    assert camera._understand(answer) == (b"", False, "broken"), answer[:30]
for shape in ((1, 1, 3), (3, 5, 3), (2000, 3000, 3)):
    pretend = types.SimpleNamespace(to_ndarray=lambda format, shape=shape: np.zeros(shape, np.uint8))
    assert camera.as_jpeg(pretend)[:2] == b"\xff\xd8", shape

# ------------------------------------------------------------------ check yourself
log = config.DATA_DIR / "turtle.log"
log.write_bytes(b"\xff\xfe junk\n12:00:00 ERROR   turtle.x: https://api.telegram.org/bot123456789:" + b"A" * 35 + b"/x\n")
count, last = selfcheck.errors()
assert count == 1 and "AAAA" not in last and "<token>" in last, last
log.write_text("12:00:00 ERROR turtle.x: could not read C:\\Users\\somebody\\secret.txt\n", "utf-8")
assert "somebody" not in selfcheck.report({"online": False}) and "no internet" in selfcheck.report({"online": False})
log.write_text("", "utf-8")
assert selfcheck.report({}).startswith(("Everything looks fine", "Something needs attention"))

# ------------------------------------------------------------------ nudges, also around 9 and midnight
todo.add("call the bank")
tasks = json.loads(todo._file().read_text("utf-8"))
tasks[0]["added"] = time.time() - 5 * 86400
store.write_json(todo._file(), tasks)
today = dt.datetime.now().replace(minute=0, second=0)
for hour in (0, 8, 21, 23):
    assert proactive.nudge(today.replace(hour=hour)) is None, hour
assert "call the bank" in proactive.nudge(today.replace(hour=9)).lower()
assert proactive.nudge(today.replace(hour=20)) is None                      # once a day
assert proactive.nudge(today.replace(hour=9) - dt.timedelta(days=30)) is None       # the clock jumped back: not old any more
for junk in (b"[]", b"{", b'{"day": 5}'):
    proactive._file().write_bytes(junk)
    assert "call the bank" in proactive.nudge(today.replace(hour=12)).lower(), junk
proactive.switch(False)
assert proactive.nudge(today.replace(hour=12) + dt.timedelta(days=1)) is None

# ------------------------------------------------------------------ the tutor
missed_by_now = {"a virus", "a computer virus", "a strong password", "a phishing email", "the padlock"}     # reported: "a"/"the" is eaten
for alias, topic in tutor._BY_NAME.items():
    if alias not in missed_by_now:
        assert tutor.parse(f"teach me about {alias}") == {"type": "tutor", "topic": topic}, alias
assert tutor.parse("") is None and tutor.parse("teach me about " + "a" * 10000) is None
assert tutor.lesson("no such thing") == tutor.topics()

# ------------------------------------------------------------------ the laptop's numbers
s = sysstats.SystemStats()
for out in ("", "N/A", "NVIDIA-SMI has failed", "a,b", "RTX, [N/A], [N/A], [N/A], [N/A], [N/A]"):
    sysstats._run = lambda args, timeout=5, out=out: out
    assert s._gpu().get("gpu", 0.0) == 0.0 and s._network() == (0.0, 0.0), out
assert s._top_apps() == []
assert sysstats.summary_sentence({}).startswith("Processor at 0 percent")

assert laptop.set_volume(-5) == "Volume 0 percent." and laptop.set_volume(10 ** 9) == "Volume 100 percent."


def too_late(command):
    raise subprocess.TimeoutExpired("powershell", 15)


real_powershell, laptop._powershell = laptop._powershell, too_late
for action in ({"type": "laptop", "do": "brightness", "value": 50}, {"type": "laptop", "do": "brightness_change", "value": 20}):
    assert "didn't work" in tools.run_actions([action], tools.Reminders())[0][0], action
laptop._powershell = real_powershell

# ------------------------------------------------------------------ apps: odd words and a broken Start menu
for words in ("", "  ", "the", "app", "😀", "a" * 5000):
    assert apps.find(words) == (None, None), words[:20]
assert apps.find("discrod")[0] == "discord"
saved_cache, real_subprocess = dict(apps._cache), apps.subprocess
for out in ("", "not json", "null", "[1, 2]", '[{"Name": null, "AppID": null}]'):
    apps.subprocess = types.SimpleNamespace(run=lambda *a, out=out, **k: types.SimpleNamespace(stdout=out), CREATE_NO_WINDOW=0)
    apps._cache.update(apps={}, time=0.0)
    assert apps.installed_apps() == {} and "couldn't find" in apps.open_app("discord"), out
apps.subprocess = real_subprocess
apps._cache.update(saved_cache)

# ------------------------------------------------------------------ start with Windows, with a pretend registry
values = {}


class Key:
    def __enter__(self): return self
    def __exit__(self, *args): pass


def query(key, name):
    if name not in values:
        raise FileNotFoundError(name)
    return values[name], 1


real_winreg = startup.winreg
startup.winreg = types.SimpleNamespace(OpenKey=lambda *a: Key(), QueryValueEx=query, HKEY_CURRENT_USER=0, KEY_SET_VALUE=0, REG_SZ=1)
assert not startup.is_enabled()
values["Turtle"] = startup.command()
assert startup.is_enabled() and startup.command().endswith('main.py"') and startup.command().count('"') == 4
startup.winreg = real_winreg

print("Last parts: all good")
