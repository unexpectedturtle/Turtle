"""tests/test_camera.py - a photo with the laptop's camera, to your own phone only. A pretend camera: the real one never goes on."""

import isolate

import threading
import time

import numpy as np
import requests

import brain
import camera
import config
import telegram_bot
import tools

av = camera._av()


# ---- the photo itself: not the first, dark pictures; the camera is always let go
class Source:
    def __init__(self, stuck=False):
        self.closed, self.stuck = False, stuck

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def decode(self, video):
        for light in range(0, 256, 40):
            time.sleep(0.02)
            yield av.VideoFrame.from_ndarray(np.full((48, 64, 3), light, np.uint8), format="rgb24")
        while self.stuck:
            time.sleep(0.05)


def brightness(jpeg):
    from PySide6.QtGui import QImage
    image = QImage.fromData(jpeg)
    assert (image.width(), image.height()) == (64, 48)
    return image.pixelColor(30, 20).red()


used = []


def camera_is(source, *names):
    camera.names = lambda: list(names or ("Webcam",))
    camera._open = lambda name: used.append(name) or (source(name) if callable(source) else source)


camera.WARM_UP = 0.08
good = Source()
camera_is(good)
picture = isolate.real_photo(3)
assert picture[:2] == b"\xff\xd8" and brightness(picture) > 100 and good.closed


def second_only(name):
    if name == "Broken":
        raise OSError("in use")
    return Source()


camera_is(second_only, "Broken", "Webcam")
assert isolate.real_photo(3) and used[-2:] == ["Broken", "Webcam"]
camera_is(lambda name: second_only("Broken"))
assert isolate.real_photo(3) == b""
camera.names = lambda: []
assert isolate.real_photo(3) == b""

# stuck: nobody waits for ever, and the next one does not pile up behind it
camera.WARM_UP = 60
stuck = Source(stuck=True)
camera_is(stuck)
begun = time.time()
assert isolate.real_photo(0.4) == b"" and isolate.real_photo(0.4) == b"" and time.time() - begun < 2
stuck.stuck = False
camera.WARM_UP = 0.08

# ---- the sentences
for words in ("take a photo with my camera", "Take a picture with the camera and send it to me", "send me a photo from my laptop camera", "take photo with my laptop camera and send me",
              "Send me a camera photo", "take a selfie with my laptop camera", "show me the camera", "take a photo with the webcam, then send it to my phone", "take a photo", "/photo",
              "Can you take a photo with my camera please?"):
    if words != "/photo":
        assert tools.quick_reply(words, remote=True)[1] == [{"type": "telegram", "do": "photo", "query": ""}], (words, tools.quick_reply(words, remote=True))
for words in ("take a photo with my camera and send it to my phone", "Take a picture with the camera and send it to me", "send me a photo from my laptop camera"):
    assert tools.quick_reply(words)[1] == [{"type": "telegram", "do": "photo", "query": ""}], words
for words in ("open the camera", "send me the photo from my trip", "take a photo", "send me a photo of my passport", "how do I take a photo with my camera", "take a screenshot",
              "remind me to take a photo with my camera"):
    got = tools.quick_reply(words)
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
tools.UI_HOOKS["phone_file"] = lambda do, query: bot.phone_file(do, query)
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
