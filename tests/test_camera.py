"""tests/test_camera.py - a photo with the laptop's camera, to your own phone only. A pretend camera: the real one never goes on.
The camera is read by a process of its own, so a camera that stops answering can be ended."""

import isolate

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np
import requests

import brain
import camera
import config
import phone_files
import telegram_bot
import tools

av = camera._av()


# ---- the photo itself: not the first, dark pictures; the camera is always let go
class Source:
    def __init__(self):
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def decode(self, video):
        for light in range(0, 256, 40):
            time.sleep(0.02)
            yield av.VideoFrame.from_ndarray(np.full((48, 64, 3), light, np.uint8), format="rgb24")


def brightness(jpeg):
    from PySide6.QtGui import QImage
    image = QImage.fromData(jpeg)
    assert (image.width(), image.height()) == (64, 48)
    return image.pixelColor(30, 20).red()


def why(job, *args):
    try:
        job(*args)
    except camera.CameraProblem as problem:
        return str(problem)
    raise AssertionError("no problem was raised")


used = []


def camera_is(source, *names):
    camera.names = lambda: list(names or ("Webcam",))
    camera._open = lambda name: used.append(name) or (source(name) if callable(source) else source)


camera.WARM_UP = 0.08
good = Source()
camera_is(good)
picture = camera._take(3)
assert picture[:2] == b"\xff\xd8" and brightness(picture) > 100 and good.closed


def second_only(name):
    if name == "Broken":
        raise OSError("in use")
    return Source()


camera_is(second_only, "Broken", "Webcam")
assert camera._take(3) and used[-2:] == ["Broken", "Webcam"]
camera_is(lambda name: second_only("Broken"))
assert why(camera._take, 3) == "in use"
camera.names = lambda: []
assert why(camera._take, 3) == "none"

# ---- the parent: what the camera process answers, and a process that hangs
ROOT = str(Path(__file__).resolve().parent.parent)
started = []


def pretend(*scripts):
    """The next camera processes run these few lines instead of camera.py."""
    waiting = list(scripts)

    def start(job, seconds, most):
        script = waiting.pop(0) if len(waiting) > 1 else waiting[0]
        started.append(subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW))
        return started[-1]
    camera._start = start


def says(header, content=b""):
    return f"import sys; sys.stdout.buffer.write({json.dumps(header).encode() + bytes([10]) + content!r})"


HANGS = "import time; time.sleep(30)"
GOOD = says({"ok": True, "size": 4, "sound": False}, b"jpeg")
pretend(GOOD)
assert isolate.real_photo(8) == b"jpeg" and not camera.busy()
for bad in ("print('rubbish')", says({"ok": True, "size": 9}, b"jpeg"), says({"ok": True, "size": 2}, b"jpeg"),
            says({"ok": False, "why": "in use"}), says([1, 2]), "raise SystemExit(3)", ""):
    pretend(bad)
    assert isolate.real_photo(8) == b"" and not camera.busy(), bad
pretend(says({"ok": False, "why": r"C:\secret\Webcam"}))
assert camera._ask("photo", 8, 8)[2] == "broken"                        # never the other side's own words

pretend(HANGS)
begun = time.monotonic()
assert isolate.real_photo(1) == b"" and time.monotonic() - begun < 3
assert started[-1].poll() is not None and not camera.busy(), "the stuck process is still there"
pretend(GOOD)
assert isolate.real_photo(8) == b"jpeg", "a stuck camera blocked the next photo"

# somebody else has the camera: a photo takes it, and tries once more when the first try fails
film = []
pretend(HANGS, GOOD)
filming = threading.Thread(target=lambda: film.append(camera.record("video", 20, lambda: True)))
filming.start()
while not camera.busy():
    time.sleep(0.01)
assert camera.record("video", 5, lambda: True)[2] == "busy"
assert isolate.real_photo(8) == b"jpeg"
filming.join(5)
assert film == [(b"", False, "taken")] and not camera.busy(), film
pretend(HANGS, says({"ok": False, "why": "in use"}), GOOD)
filming = threading.Thread(target=lambda: camera.record("video", 20, lambda: True))
filming.start()
while not camera.busy():
    time.sleep(0.01)
assert isolate.real_photo(8) == b"jpeg"
filming.join(5)

# sound never blocks a photo, and "stop" ends the process
go = [True]
film.clear()
pretend(HANGS, GOOD)
listening = threading.Thread(target=lambda: film.append(camera.record("sound", 20, lambda: go[0])))
listening.start()
time.sleep(0.3)
assert not camera.busy() and isolate.real_photo(8) == b"jpeg" and not film
go[0] = False
listening.join(5)
assert film == [(b"", False, "stopped")] and all(child.poll() is not None for child in started), film

# the real process: Python itself and not the venv's starter, and in a test it opens nothing
python, env = camera._python()
child = subprocess.Popen([python, "-c", "import os, sys; print(os.getpid()); print(sys.prefix)"], env=env,
                         stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
pid, prefix = child.communicate(timeout=30)[0].split("\n")[:2]
assert int(pid) == child.pid and os.path.normcase(prefix) == os.path.normcase(sys.prefix), (pid, child.pid, prefix)
assert os.environ["TURTLE_NO_CAMERA"] == "1"
camera._start = isolate.real_start
for job in ("photo", "video", "sound"):
    assert camera._ask(job, 3, 20) == (b"", False, "refused"), job
usual = sys.executable, sys._base_executable                          # as Turtle itself runs, without a window
sys.executable, sys._base_executable = (str(Path(one).with_name("pythonw.exe")) for one in usual)
assert camera._python()[0].endswith("pythonw.exe") and camera._ask("photo", 3, 20)[2] == "refused"
python, env = camera._python()                                        # and its answer arrives byte for byte
whole = bytes(range(256)) * 1000
done = subprocess.run([python, "-c", f"import sys; sys.path.insert(0, {ROOT!r}); import camera; camera._answer(bytes(range(256)) * 1000)"],
                      env=env, capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
assert camera._understand(done.stdout) == (whole, False, "")
sys.executable, sys._base_executable = usual

# the whole way with a pretend camera: camera.py's own code in the other process
script = f"""import sys
sys.path.insert(0, {ROOT!r})
import numpy as np, camera
av = camera._av()
class Source:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def decode(self, video):
        while True:
            yield av.VideoFrame.from_ndarray(np.full((48, 64, 3), 200, np.uint8), format="rgb24")
camera.WARM_UP, camera.names, camera._open = 0.05, lambda: ["Webcam"], lambda name: Source()
camera._child(["photo", "8", "8"])
"""
pretend(script)
assert brightness(isolate.real_photo(8)) > 150

# a process whose parent is gone, or that runs past its time, ends by itself
orphan = f"""import sys, time
sys.path.insert(0, {ROOT!r})
import camera
camera._die_with_parent(0.5)
time.sleep(30)
"""
assert subprocess.run([sys.executable, "-c", orphan], creationflags=subprocess.CREATE_NO_WINDOW, timeout=20).returncode == 1
# and when the one that started it is gone, long before its time
grandchild = f"import sys, time; sys.path.insert(0, {ROOT!r}); import camera; camera._die_with_parent(60); time.sleep(60)"
middle = f"""import subprocess, sys, time
sys.path.insert(0, {ROOT!r})
import camera
python, env = camera._python()
subprocess.Popen([python, "-c", {grandchild!r}], env=env, stdout=sys.stdout, creationflags=subprocess.CREATE_NO_WINDOW)
time.sleep(1.5)
"""
begun = time.monotonic()
subprocess.run([sys.executable, "-c", middle], stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)       # waits for both
assert time.monotonic() - begun < 15
camera._start = isolate._no_camera_process

# ---- no test ever reaches the microphone
import sounddevice  # noqa: E402

for job in (sounddevice.InputStream, sounddevice.rec):
    try:
        job()
        raise AssertionError(job)
    except OSError:
        pass

# ---- the sentences
for words in ("take a photo with my camera", "Take a picture with the camera and send it to me", "send me a photo from my laptop camera", "take photo with my laptop camera and send me",
              "Send me a camera photo", "take a selfie with my laptop camera", "show me the camera", "take a photo with the webcam, then send it to my phone", "take a photo", "/photo",
              "Can you take a photo with my camera please?"):
    if words != "/photo":
        assert tools.quick_reply(words, remote=True)[1] == [{"type": "telegram", "do": "photo", "query": ""}], (words, tools.quick_reply(words, remote=True))
for words in ("take photo", "Take photo from my laptop and send me", "take a photo from my laptop", "make a photo", "take another photo", "take a quick photo", "send photo", "send me photo",
              "take a photo from the computer and send it to my phone", "take photo and send me"):
    assert phone_files.parse(words, remote=True) == ("photo", ""), words             # the bot reads the whole message first
    assert not phone_files.parse(words), words                                       # not by voice at the laptop
for words in ("take a photo with my camera and send it to my phone", "Take a picture with the camera and send it to me", "send me a photo from my laptop camera"):
    assert tools.quick_reply(words)[1] == [{"type": "telegram", "do": "photo", "query": ""}], words
for words in ("open the camera", "send me the photo from my trip", "take a photo", "send me a photo of my passport", "how do I take a photo with my camera", "take a screenshot",
              "remind me to take a photo with my camera"):
    got = tools.quick_reply(words)
    assert not got or not any(a.get("do") == "photo" for a in got[1]), (words, got)
for words in ("send me a photo from my laptop", "send photo from my computer", "take the photo from my laptop and send it to me", "make a picture", "make me a picture of a cat", "take a photo from my trip", "send me the photo", "take a photo of my passport", "send the photo", "take a photo and send it to Anna", "don't take a photo", "how do I take photo",
              "remind me to take photo"):
    got = tools.quick_reply(words, remote=True)
    assert not got or not any(a.get("do") == "photo" for a in got[1]), (words, got)
got = tools.quick_reply("send me the photo of my passport", remote=True)
assert got[1][0]["do"] == "send_file", got

# ---- through the bot
sent, pictures = [], []


class Answer:
    status_code = 200

    def json(self):
        return {"ok": True, "result": {}}


def fake_post(url, json=None, data=None, files=None, timeout=0):
    sent.append(json["text"]) if json is not None else pictures.append((url.rsplit("/", 1)[1], *next(iter(files.values()))[:2]))
    return Answer()


telegram_bot.requests.post = requests.post = fake_post
telegram_bot.load_token = lambda: "T"
brain.internet_available = lambda timeout=1.5: False
bot = telegram_bot.Bot(tools.Reminders())
bot._stop = threading.Event()
tools.UI_HOOKS["phone_file"] = lambda *asked: bot.phone_file(*asked)
telegram_bot.change(owner=1, phone_files=True)
taken = []
camera.photo = lambda seconds=8: taken.append(1) or b"jpeg"


def write(words, who=1):
    before = len(sent)
    bot.handle("T", {"from": {"id": who}, "chat": {"id": who, "type": "private"}, "text": words, "date": time.time()})
    return sent[-1] if len(sent) > before else None


for words in ("/photo", "take a photo with my camera"):                    # files alone are not enough for the camera
    assert "let my phone control my laptop" in write(words) and not taken and not pictures, words
telegram_bot.change(phone_control=True)
assert write("/photo") == "Here's the photo." and pictures == [("sendPhoto", "photo.jpg", b"jpeg")]
assert write("take a picture with the camera and send it to me") == "Here's the photo." and len(pictures) == 2
said = write("set the volume to 20 and take a photo with my camera")
for _ in range(50):
    if len(pictures) > 2:
        break
    time.sleep(0.05)
assert len(pictures) == 3 and "Telegram" not in said, (said, pictures)
assert write("/photo", who=2) is None and len(pictures) == 3
camera.photo = lambda seconds=8: b""
assert "couldn't take a photo" in write("/photo") and len(pictures) == 3
assert not [f for f in config.DATA_DIR.rglob("*") if f.suffix in (".jpg", ".png")]             # only in memory
assert not brain.allowed({"type": "telegram", "do": "photo"})
print("test_camera ok")
