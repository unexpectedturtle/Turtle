"""tests/test_only_in_the_chat.py - what your phone asks for goes to the Telegram chat and nowhere else: nothing of it is saved on the laptop.
A pretend camera, microphone, screen and Telegram."""

import isolate

import os
import queue
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import requests

import brain
import camera
import config
import pc
import phone_files
import telegram_bot
import tools
import voice_note

DATA = Path(config.DATA_DIR).resolve()
os.environ["TMP"] = os.environ["TEMP"] = tempfile.tempdir = str(DATA / "temporary")          # a file for a moment is a file too
(DATA / "temporary").mkdir()

written = []                                   # every file that is opened for writing


def watch(event, details):
    if event == "open" and isinstance(details[0], (str, bytes, os.PathLike)):
        mode, flags = details[1], details[2] or 0
        if set(mode) & set("wax+") if isinstance(mode, str) else flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            written.append(os.fsdecode(details[0]))


sys.addaudithook(watch)
(DATA / "try.txt").write_text("x", encoding="utf-8")
os.close(os.open(DATA / "try.txt", os.O_WRONLY))
assert [Path(one).name for one in written] == ["try.txt"] * 2, written                       # the watcher sees both ways of writing
(DATA / "try.txt").unlink()

av = camera._av()
camera.WARM_UP = 0.1


class Webcam:
    width, height = 64, 48

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def decode(self, video):
        for n in range(1000):
            time.sleep(0.03)
            yield av.VideoFrame.from_ndarray(np.full((48, 64, 3), n % 250, np.uint8), format="rgb24")


class Ear:
    def __init__(self):
        self.frames = queue.Queue()

    def read(self, timeout=1.0):
        return (np.sin(np.arange(1280) * 0.3) * 9000).astype(np.int16)

    def clear(self):
        pass

    stop = clear


camera.names, camera._open, camera._microphone = lambda: ["Webcam"], lambda name: Webcam(), Ear
camera.photo = lambda seconds=8: camera._take(seconds)                                         # what its own small process does
camera.record = lambda job, seconds, goes_on: (*camera._film(0.3), "") if job == "video" else (camera._listen(0.3), True, "")          # the length is tested in test_video.py

saved, sent, posted = [], [], []
pc.screenshot = lambda: saved.append("screenshot") or pc.SHOT_SAVED
real_screen = lambda: phone_files.as_png(2, 2, bytes(range(16)))
phone_files.whole_screen = real_screen
pc.windows = lambda hidden=False: [(1, "notepad", "Notes")]
brain.internet_available = lambda timeout=1.5: False
ai = {}
brain.Brain.ask = lambda self, prompt, system=None: (setattr(self, "last_source", "claude"), {"say": ai["say"], "actions": list(ai["actions"])})[1]


class Answer:
    status_code, content = 200, b""

    def __init__(self, result=None):
        self.result = result or {}

    def json(self):
        return {"ok": True, "result": self.result}


def post(url, json=None, data=None, files=None, timeout=0):
    if files:
        posted.append(next(iter(files.values()))[:2])
    elif url.endswith("getFile"):
        return Answer({"file_path": "voice/1.oga"})
    elif "text" in (json or {}):
        sent.append(json["text"])
    return Answer()


telegram_bot.requests.post = requests.post = post
telegram_bot.load_token = lambda: "T"
bot = telegram_bot.Bot(tools.Reminders(), shown=lambda title, words, seconds: True)
bot._stop = threading.Event()
told = []
bot.notify = lambda title, words: told.append(words)
tools.UI_HOOKS["phone_file"] = lambda *asked: bot.phone_file(*asked)


def still():
    """Waits until everything that was asked for has arrived."""
    end = time.monotonic() + 15
    while any(thread.name.endswith(("(go)", "(job)", "(work)")) or "Telegram" in thread.name for thread in threading.enumerate()) and time.monotonic() < end:
        time.sleep(0.01)
    assert bot.recording.acquire(timeout=15)
    bot.recording.release()


def write(words, files=True, control=False, **more):
    """[the answers in the chat], [the names of what arrived]"""
    telegram_bot.change(owner=1, phone_files=files, phone_control=control)
    for some in (saved, sent, posted, told):
        some.clear()
    bot.handle("T", {"from": {"id": 1}, "chat": {"id": 1, "type": "private"}, "text": words, "date": time.time(), **more})
    still()
    assert not saved, (words, "saved on the laptop")
    return list(sent), [name for name, content in posted if content]


# ---- "take a screenshot", written on the phone, is a picture in the chat
for words in ("take a screenshot", "Take a screenshot please", "can you take a screenshot", "take screenshot from my laptop", "/screenshot", "send me a screenshot"):
    said, came = write(words)
    assert came == ["screen.png"] and "saved" not in " ".join(said).lower(), (words, said, came)
for words in ("mute the laptop and take a screenshot", "take a screenshot and mute the laptop"):                 # one of several wishes, without control of the laptop
    said, came = write(words)
    assert came == ["screen.png"] and "can't" not in " ".join(said), (words, said, came)
ai.update(say="Done, I saved it in your Pictures folder.", actions=[{"type": "laptop", "do": "screenshot"}])         # understood by the AI
said, came = write("I would love to look at my laptop right now")
assert came == ["screen.png"] and "saved" not in " ".join(said), (said, came)

# ---- only a phone that may have pictures of the screen gets one
for words in ("take a screenshot", "can you take a screenshot", "I would love to look at my laptop right now", "mute the laptop and take a screenshot"):
    said, came = write(words, files=False)
    assert not came and 'let my phone get my files' in " ".join(said), (words, said, came)

# ---- when there is no picture, the chat hears why, not only the laptop
for words in ("take a screenshot", "/screenshot", "open Spotify, take a screenshot and send it to me"):
    phone_files.whole_screen = lambda: b""
    said, came = write(words, control=True)
    assert not came and "locked" in " ".join(said), (words, said, told)
    phone_files.whole_screen = real_screen
    pc.windows = lambda hidden=False: [(1, "keepassxc", "Passwords.kdbx - KeePassXC")]
    said, came = write(words, control=True)
    assert not came and "password" in " ".join(said).lower(), (words, said, told)
    pc.windows = lambda hidden=False: [(1, "notepad", "Notes")]
said, came = write("open Spotify and send my CV to my phone", control=True)
assert not came and "couldn't find a file" in " ".join(said), (said, told)

# ---- said at the laptop it stays as it was: saved, or sent to the phone when you say so
at_laptop = brain.Brain(tools.Reminders())
for words, kept, came in (("take a screenshot", ["screenshot"], []), ("take a screenshot and send it to my phone", [], ["screen.png"])):
    saved.clear(), posted.clear(), sent.clear(), told.clear()
    at_laptop.handle(words)
    still()
    assert (saved, [name for name, _ in posted]) == (kept, came) and not sent, (words, saved, posted, sent)
phone_files.whole_screen = lambda: b""
at_laptop.handle("take a screenshot and send it to my phone")
still()
assert told and not sent, (told, sent)                                             # asked at the laptop: answered at the laptop
phone_files.whole_screen = real_screen

# ---- the AI alone can't pretend that the phone asked, and without the permission nothing goes out on any way
telegram_bot.change(phone_files=False, phone_control=False)
ai.update(say="Okay.", actions=[{"type": "laptop", "do": "screenshot", "phone": True}])
saved.clear(), posted.clear(), sent.clear()
at_laptop.handle("I would love to look at my laptop right now")
still()
assert saved == ["screenshot"] and not posted and not sent, (saved, posted, sent)
for do in ("screenshot", "send_file", "photo"):
    assert "at the laptop first" in bot.phone_file(do, "cv", True), do
still()
assert not posted

# ---- nothing of it is written on the laptop, not even for a moment
spoken = voice_note.to_ogg((np.sin(np.arange(16000) * 0.3) * 9000).astype(np.int16), 16000)
telegram_bot.requests.get = lambda url, **more: type("Voice", (Answer,), {"content": spoken, "headers": {}})()
bot.hear = lambda samples: "take a video"
arrived = [spoken]
for words, name in (("", "video.mp4"), ("take a video", "video.mp4"), ("/video 1", "video.mp4"), ("take a one second video with my camera and send me", "video.mp4"), ("/sound 1", "turtle.ogg"),
                    ("record the sound for a second", "turtle.ogg"), ("/photo", "photo.jpg"), ("take a photo", "photo.jpg"), ("take a screenshot", "screen.png"), ("/screenshot", "screen.png")):
    written.clear()
    said, came = write(words, control=True, **{} if words else {"voice": {"file_id": "x", "duration": 1, "file_size": len(spoken)}})       # "take a video", spoken
    assert came == [name], (words, said, came)
    arrived += [content for _, content in posted]
    elsewhere = [one for one in written if Path(one).resolve().parent != DATA or Path(one).suffix not in (".txt", ".json", ".log", ".tmp")]
    assert not elsewhere, (words, elsewhere)
written.clear()
bot.send_pictures([("photo.jpg", arrived[-3], "Photo"), ("screen.png", arrived[-1], "Document")])                  # what the guard sends
still()
assert not [one for one in written if Path(one).resolve().parent != DATA], written
assert len(arrived) == 11 and all(len(content) > 60 for content in arrived), [len(content) for content in arrived]
for path in DATA.rglob("*"):
    inside = path.read_bytes() if path.is_file() else b""
    assert not any(content[:60] in inside or content[-60:] in inside for content in arrived), path
assert not list((DATA / "temporary").iterdir())
print("only in the chat: ok")
