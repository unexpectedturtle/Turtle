"""
test_robust.py - things that go wrong in real life: an unplugged microphone or screen, a damaged
file, a closed widget. Also checks that the assistant can be given another name.

Opens no apps, presses no keys and uses no real microphone.   Run:  python tests/test_robust.py
"""

import os
import subprocess
import sys
import threading
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import isolate  # noqa: F401,E402  (must come before any Turtle module)
import numpy as np  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

import apps  # noqa: E402
import audio  # noqa: E402
import config  # noqa: E402
import laptop  # noqa: E402
import listener  # noqa: E402
import main  # noqa: E402
import mascot  # noqa: E402
import media  # noqa: E402
import pc  # noqa: E402
import settings  # noqa: E402
import settings_ui  # noqa: E402
import sysstats  # noqa: E402
import ui  # noqa: E402
import voice  # noqa: E402
import widgets  # noqa: E402

app = QApplication([])


def wait_for(condition, seconds=10):
    end = time.time() + seconds
    while not condition() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    return condition()


# ------------------------------------------------------------------ the microphone goes away
class DeadMic:
    def read(self, timeout=1.0): return None
    def clear(self): pass


started = time.time()
assert listener.record_utterance(DeadMic(), timeout=3) is None and time.time() - started < 2


class CutOff(DeadMic):
    """Someone is talking, then the microphone is unplugged."""
    def __init__(self): self.left = 12

    def read(self, timeout=1.0):
        self.left -= 1
        return (np.random.default_rng(self.left).normal(0, 6000, config.FRAME_SAMPLES)).astype(np.int16) if self.left > 0 else None


listener_vad, listener.webrtcvad.Vad = listener.webrtcvad.Vad, lambda level: types.SimpleNamespace(is_speech=lambda *a: True)
assert len(listener.record_utterance(CutOff(), timeout=3)) > 0          # keeps what was said
listener.webrtcvad.Vad = listener_vad

opened = []


class FakeStream:
    def __init__(self, device=None, **_):
        opened.append(device)
        if device == 7:
            raise OSError("no such microphone")

    def start(self): pass
    def stop(self): raise OSError("already gone")
    def close(self): pass


real = audio.sd
audio.sd = types.SimpleNamespace(InputStream=FakeStream, _terminate=lambda: None, _initialize=lambda: None)
mic = audio.Microphone(device=7)
mic.start()
assert opened == [7, None], "should fall back to the default microphone"
mic.restart()
assert opened[-1] is None and mic.stream
audio.sd = real


class Signals:
    def __getattr__(self, name): return types.SimpleNamespace(emit=lambda *a: None)


class LoopMic(DeadMic):
    restarts, sound = 0, None

    def read(self, timeout=0.5):
        clock[0] += 1
        if clock[0] > 100:
            turtle.running = False
        return self.sound

    def restart(self): LoopMic.restarts += 1


clock = [0]
turtle = main.Assistant(Signals())
turtle.mic = LoopMic()
due = [[{"text": "stretch"}]]
turtle.reminders = types.SimpleNamespace(pop_due=lambda: due.pop() if due else [])
failed = []
turtle.announce_reminder = lambda text, late=False: failed.append(text) or 1 / 0               # the speakers fail during a reminder
real_time, main.time = main.time, types.SimpleNamespace(time=lambda: float(clock[0]))
turtle.loop()
assert clock[0] > 100 and failed == ["stretch"], "an error in a reminder must not stop the loop"
assert LoopMic.restarts == 2, LoopMic.restarts               # after 10 empty reads, then 60 later


def long_alarm(text, late=False):
    failed.append(text)
    clock[0] += 8                                            # ringing takes longer than a dead microphone


LoopMic.restarts, LoopMic.sound, clock[0], turtle.running = 0, np.zeros(config.FRAME_SAMPLES, np.int16), 0, True
due.append([{"text": "wake up"}])
turtle.announce_reminder = long_alarm
turtle.loop()
assert LoopMic.restarts == 0 and not due and failed == ["stretch", "wake up"], "a ringing alarm is not a broken microphone"
main.time = real_time

# ------------------------------------------------------------------ "only my voice" works straight away
turtle.voice_id = types.SimpleNamespace(voiceprint=np.array([1.0, 0.0]), embed=lambda sound: np.array([0.0, 1.0]))
config.ONLY_MY_VOICE = True
assert turtle.knows_voice() and not turtle.is_my_voice(None)
config.ONLY_MY_VOICE = False
assert not turtle.knows_voice() and turtle.is_my_voice(None)
config.ONLY_MY_VOICE = True

# ------------------------------------------------------------------ widgets
real_ask, widgets.ask_claude_plain = widgets.ask_claude_plain, lambda question: "Paris <b>"
chat = widgets.ClaudeWidget()
for question in ("Capital of France?", "And again?"):
    chat.input.setText(question)
    chat.ask()
    assert "Thinking..." in chat.output.toPlainText()
    assert wait_for(chat.input.isEnabled)
words = chat.output.toPlainText()
assert "Thinking" not in words and words.count("Paris <b>") == 2 and "Capital of France?" in words, words
widgets.ask_claude_plain = real_ask

manager = widgets.WidgetManager()
manager.create("clock", 15000, 9000, save=False)            # it was on a screen that is gone now
manager.create("clock", 60, 70, save=False)
assert any(s.availableGeometry().intersects(manager.widgets[0].geometry()) for s in app.screens())
assert (manager.widgets[1].x(), manager.widgets[1].y()) == (60, 70)

# ------------------------------------------------------------------ a damaged settings file
for bad in ("Infinity", "NaN", "1e999", "-5"):
    settings.FILE.write_text('{"MAX_FOLLOW_UPS": %s, "GREET_ON_WAKE": false}' % bad, "utf-8")
    assert settings.load() == {"GREET_ON_WAKE": False}, bad
settings.FILE.unlink()

# ------------------------------------------------------------------ apps, Spotify, brightness, stats
apps._cache.update(apps={"chatgpt": "A!a", "telegram": "B!b", "google chrome": "C!c"}, time=time.time())
assert apps.find("chatgpt")[0] == "chatgpt" and apps.find("telegram")[0] == "telegram"
assert apps.find("chrome")[0] == "google chrome" and apps.find("vs code") == (None, None)

pressed = []
sys.modules["keyboard"] = types.SimpleNamespace(send=pressed.append)
real_windows, real_ctypes, real_sleep = pc.windows, media.ctypes, media.time.sleep
for in_front, keys in ((11, ["enter"]), (99, [])):           # 99 = a chat window stayed in front
    pressed.clear()
    pc.windows = lambda: [(5, "chrome", "Spotify - Web Player"), (11, "spotify", "Spotify Premium")]
    front = types.SimpleNamespace(SetForegroundWindow=lambda h: 1)
    front.GetForegroundWindow = type("F", (), {"__call__": lambda self, value=in_front: value})()
    media.ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(user32=front), c_void_p=real_ctypes.c_void_p)
    media.time.sleep = lambda seconds: None
    media._press_enter_in_spotify()
    media.time.sleep = real_sleep
    assert pressed == keys, (in_front, pressed)
pc.windows, media.ctypes = real_windows, real_ctypes
del sys.modules["keyboard"]

real_shell, sent = laptop._powershell, []
laptop._powershell = lambda command: sent.append(command) or "done"
assert laptop.set_brightness(1) == "Brightness 10 percent." and "Brightness=10" in sent[0]
laptop._powershell = lambda command: ""
assert laptop.set_brightness(50).startswith("Sorry")
laptop._powershell = real_shell

ran, real_run = [], sysstats._run                            # the small System widget starts no netstat or tasklist all day long
sysstats._run = lambda command: ran.append(command[0]) or ""
for small in (True, False):
    ran.clear()
    stats = sysstats.SystemStats(interval=0.02, small=small)
    stats.start()
    time.sleep(0.3)
    stats.stop()
    assert ("tasklist" in ran) == ("netstat" in ran) == (not small), (small, set(ran))
    assert stats.snapshot()[0]["ram"] > 0
for old in [t for t in threading.enumerate() if t.name == "system-stats"]:         # the last look of these may still be going on
    old.join(20)
sysstats._run = real_run
stats = sysstats.SystemStats(interval=0.05)
stats.refresh = lambda slow=False, quick=False: time.sleep(0.2)
started = time.time()
for _ in range(5):                                           # open and close the dashboard quickly
    stats.start()
    stats.stop()
stats.start()
assert time.time() - started < 0.15, "opening the dashboard must not freeze the window"
time.sleep(0.6)
assert sum(t.name == "system-stats" for t in threading.enumerate()) == 1
stats.stop()

# ------------------------------------------------------------------ quitting in the middle of a sentence
class SlowSpeaker:
    """Stands in for the real speakers: takes a moment to play and to close."""
    open = False

    def __init__(self, **_): pass
    def __enter__(self): SlowSpeaker.open = True; return self
    def __exit__(self, *_): time.sleep(0.3); SlowSpeaker.open = False
    def write(self, block): time.sleep(0.02)


sentence = types.SimpleNamespace(audio_int16_array=np.zeros(22050 * 5, np.int16))
speaker = voice.Voice.__new__(voice.Voice)
speaker._stop, speaker.speaking, speaker.settings, speaker.sample_rate = threading.Event(), False, None, 22050
speaker.piper = types.SimpleNamespace(synthesize=lambda text, settings: iter([sentence]))
real_stream, voice.sd.OutputStream = voice.sd.OutputStream, SlowSpeaker
leaving = main.Assistant(Signals())
leaving.voice = speaker
leaving.run = lambda: [speaker.speak("one"), speaker.speak("two")]     # "two" must never start
leaving.start()
assert wait_for(lambda: SlowSpeaker.open)
started = time.time()
leaving.stop()
leaving.wait_until_quiet()
assert not SlowSpeaker.open and not leaving.is_alive() and time.time() - started < 2, "quitting must wait for the speakers"
voice.sd.OutputStream = real_stream

# ------------------------------------------------------------------ the main window
window, clicked = ui.OrbWindow(), []
for name in ("mic", "dashboard", "settings", "log"):
    getattr(window, name + "_clicked").connect(lambda name=name: clicked.append(name))


def click(name):
    QTest.mouseClick(window, Qt.LeftButton, pos=window.buttons[name].center().toPoint())
    window.grab()


window.set_state("listening")
window.grab()
click("expand")
assert not window.compact
for name in ("mic", "stats", "settings", "terminal"):
    click(name)
assert clicked == ["mic", "dashboard", "settings", "log"], clicked
click("minimize")
assert window.compact
window.set_caption(you="word " * 100, turtle="a very long answer " * 100)
assert not window.compact, "long answers need the big window"
for state in ("idle", "thinking", "speaking"):
    window.set_state(state)
    assert not window.grab().isNull()
window.ASSETS, ui.ASSETS = ui.ASSETS, ui.ASSETS / "missing"      # the pictures are gone: still works
window.art.clear()
window.layers.clear()
assert not window.grab().isNull()
ui.ASSETS = window.ASSETS
window.hide()

real_assets, mascot.ASSETS = mascot.ASSETS, mascot.ASSETS / "missing"
for folder in (mascot.ASSETS, real_assets):                      # the robot turtle, without and with its pictures
    mascot.ASSETS = folder
    for mood in [*mascot.TRICKS, "listening", "thinking", "speaking", "sleeping"]:
        pet = mascot.Mascot()
        pet.do_trick(mood) if mood in mascot.TRICKS else pet.set_state(mood)
        picture = pet.grab().toImage()
        solid = sum(picture.pixelColor(x, y).alpha() > 200 for x in range(0, 200, 4) for y in range(40, 160, 4))
        assert solid > 150, (folder, mood, solid)
assert all(not pet._part(name).isNull() for name in (*mascot.LEGS, "head", "body", "glow", "closed"))

page = settings_ui.SettingsWindow()
for _ in range(2):                                               # also after "Reset to defaults"
    page.ensurePolished()
    title = next(label for label in page.findChildren(QLabel) if label.text() == "LISTENING")
    title.ensurePolished()
    assert title.palette().windowText().color().name() == "#3cbeff", "the settings page lost its style"
    page._fill()

# ------------------------------------------------------------------ another name
check = '''
import isolate, re, config, main, tools, brain, train_wake_word as tw
assert config.WAKE_MODEL.name == "hey_shelby.onnx" and tw.POSITIVE.name == "positive_shelby"
assert tw.CACHE.name == "training_cache_shelby.npz" and "Hey Shelby" in tw.POSITIVE_TEXTS
assert not any("shelby" in c.lower() and c.lower().startswith("hey") for c in tw.CONFUSABLE)
turtles = config._SOUNDS["turtle"]
for yes in ("hey, tardle!", "hey terdle", "hey turtle", "hey tuttle"): assert re.search(turtles, yes), yes
for no in ("hey, tardy", "hey turner", "hey tartar", "hey hurdle", "hey total", "hey tyler", "a lovely girdle"): assert not re.search(turtles, no), no
for yes in ("hey shelby", "hey, shelbie.", "hey shelvy"): assert re.search(main.WAKE_SOUNDS, yes), yes
for no in ("hey sheldon", "hey shelly", "on the shelf", "it shall begin", "she'll be late"): assert not re.search(main.WAKE_SOUNDS, no), no
assert main.strip_wake_words("Hey Shelby, what time is it?") == "what time is it?"
assert "Shelby" in tools.quick_reply("who are you")[0] and brain.SYSTEM_PROMPT.startswith("You are Shelby")
for said in ("shelby what time is it", "turtle what time is it"): assert tools.quick_reply(said)[0].startswith("It's"), said
'''
done = subprocess.run([sys.executable, "-c", check], cwd=os.path.dirname(os.path.abspath(__file__)), text=True,
                      capture_output=True, env={**os.environ, "TURTLE_NAME": "Shelby"})
assert done.returncode == 0, done.stderr
assert config.NAME == "Turtle" and config.WAKE_MODEL.name == "hey_turtle.onnx"

print("all robustness checks passed")
