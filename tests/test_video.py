"""tests/test_video.py - a video with sound, or only the sound. A pretend camera and a pretend microphone: the real ones never go on."""

import isolate

import io
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

import camera
import voice_note

av = camera._av()
ROOT = str(Path(__file__).resolve().parent.parent)
camera.WARM_UP = 0.1
moment = [float("inf"), float("inf")]                  # when the flash is seen and the beep is heard: from, until


class Source:
    def __init__(self, width=64, height=48, stops_after=None):
        self.width, self.height, self.stops_after, self.closed = width, height, stops_after, False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def decode(self, video):
        begun = time.perf_counter()
        while self.stops_after is None or time.perf_counter() - begun < self.stops_after:
            time.sleep(0.05)
            light = 255 if moment[0] <= time.perf_counter() < moment[1] else 0
            yield av.VideoFrame.from_ndarray(np.full((self.height, self.width, 3), light, np.uint8), format="rgb24")
        raise OSError("the camera was pulled out")


class Ear:
    """A microphone that hands over 80 ms at a time, as they pass."""

    def __init__(self):
        self.frames, self.on = queue.Queue(), True
        threading.Thread(target=self._hear, daemon=True).start()

    def _hear(self):
        upto = time.perf_counter()
        while self.on:
            time.sleep(0.02)
            while time.perf_counter() >= upto + 0.08:
                when = upto + np.arange(1280) / 16000
                beep = (when >= moment[0]) & (when < moment[1])
                self.frames.put((beep * 20000 * np.sin(np.arange(1280) * 0.4)).astype(np.int16))
                upto += 0.08

    def read(self, timeout=1.0):
        try:
            return self.frames.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear(self):
        while not self.frames.empty():
            self.frames.get()

    def stop(self):
        self.on = False


class Deaf(Ear):
    def _hear(self):
        pass

    def read(self, timeout=1.0):
        return None


def nobody():
    raise camera.CameraProblem("no microphone")


ears = []


def with_(source=None, ear=Ear):
    source = source or Source()
    camera.names, camera._open = lambda: ["Webcam"], lambda name: source
    camera._microphone = lambda: ears.append(ear()) or ears[-1]
    return source


def look(content):
    """(the picture's size, [(time, brightness)], the sound, when the sound starts)."""
    with av.open(io.BytesIO(content)) as film:
        pictures = [(float(f.time), f.to_ndarray(format="rgb24").mean()) for f in film.decode(video=0)]
        size = film.streams.video[0].codec_context.width, film.streams.video[0].codec_context.height
    with av.open(io.BytesIO(content)) as film:
        if not film.streams.audio:
            return size, pictures, None, 0.0, 0
        frames = list(film.decode(audio=0))
    sound = np.concatenate([f.to_ndarray().reshape(-1) for f in frames])
    return size, pictures, sound, float(frames[0].time), frames[0].sample_rate


def why(job, *args):
    try:
        job(*args)
    except camera.CameraProblem as problem:
        return str(problem)
    raise AssertionError("no problem was raised")


# ---- picture and sound, both as long as asked, a flash and a beep at the same moment stay together
source = with_()
moment[:] = time.perf_counter() + 1.2, time.perf_counter() + 1.5
content, has_sound = camera._film(2)
size, pictures, sound, starts, rate = look(content)
assert has_sound and size == (64, 48) and source.closed and not ears[-1].on
assert abs(pictures[-1][0] - 2) <= 0.2, pictures[-1]
assert abs(starts + len(sound) / rate - 2) <= 0.2, len(sound) / rate
flash = next(at for at, light in pictures if light > 128)
beep = starts + np.argmax(np.abs(sound) > 0.2) / rate
assert abs(flash - beep) <= 0.15 and 0.5 < flash < 1.6, (flash, beep)

# ---- odd sizes become even ones, a big picture is made smaller, and no microphone still gives a video
for width, height, becomes in ((65, 47, (64, 46)), (1921, 1081, (1280, 720))):
    with_(Source(width, height), nobody)
    content, has_sound = camera._film(0.4)
    size, pictures, sound, _, _ = look(content)
    assert size == becomes and not has_sound and sound is None and pictures, (size, becomes)
with_(ear=Deaf)
content, has_sound = camera._film(0.4)
assert not has_sound and look(content)[2] is None
# a camera that is pulled out keeps what it had, and the sound is as long as the picture
with_(Source(stops_after=0.8))
size, pictures, sound, starts, rate = look(camera._film(5)[0])
assert 0.3 < pictures[-1][0] < 1.2 and abs(starts + len(sound) / rate - pictures[-1][0]) <= 0.25, (pictures[-1][0], len(sound) / rate)
with_(Source(stops_after=0))
assert why(camera._film, 1) == "in use"
camera.names = lambda: []
assert why(camera._film, 1) == "none" and not ears[-1].on

# ---- only the sound: a voice message, and the camera stays off
with_()
camera._open = lambda name: (_ for _ in ()).throw(AssertionError("sound needs no camera"))
heard = voice_note.from_ogg(camera._listen(1))
assert abs(len(heard) / 16000 - 1) <= 0.1 and not ears[-1].on, len(heard)
camera._microphone = Deaf
assert why(camera._listen, 1) == "no microphone"

# ---- the other process: a video comes back with its sound, and a missing PyAV is a plain word
script = f"""import sys
sys.path.insert(0, {ROOT!r})
import camera
camera._film = lambda seconds: (b"film", True)
camera._child(["video", "1", "20"])
"""
blocked = f"""import sys
sys.path.insert(0, {ROOT!r})
import camera
def missing(): raise ImportError("blocked")
camera._av = missing
camera._child([sys.argv[1], "1", "20"])
"""


def answer(*command):
    return camera._understand(subprocess.run([sys.executable, "-c", *command], capture_output=True, timeout=30,
                                             creationflags=subprocess.CREATE_NO_WINDOW).stdout)


assert answer(script) == (b"film", True, "")
for job in ("photo", "video", "sound"):
    assert answer(blocked, job) == (b"", False, "no pyav"), job
# ---- the sentences: only what clearly asks for a recording
import phone_files
import tools

VIDEO = {"film a 5 second video with my camera and send me": 5, "film the 5-second video with my camera and send me": 5,
         "Film a ten second video, please": 10, "record a ten second video and send it to me": 10, "take a 20 second video with the webcam": 20,
         "send me a 10s video": 10, "film for 10 seconds": 10, "film me": 5, "film the room for half a minute": 30, "record a video": 5,
         "record a video with sound": 5, "take a video": 5, "send me a video from my camera": 5, "can you film a video for a minute and a half": 90,
         "Turtle, record a 2 minute video and send it to my phone": 120,
         "take video from my laptop and send me": 5, "record a video from my laptop": 5, "take a short video": 5, "take another video": 5, "take a video of 20 seconds": 20,
         "film my room": 5, "take a video of my room for 10 seconds": 10, "Take video for 10 seconds from my laptop and send it to me": 10, "record a 10 second video of the room": 10,
         "film a forty-five second video": 45, "film a 10seconds video": 10, "take a 2min video": 120, "take a second video": 5}
SOUND = {"record 10 seconds of sound and send it to me": 10, "record the sound for half a minute": 30, "record only the sound": 10,
         "send me 10 seconds of audio": 10, "make a 10 second sound recording": 10, "record a minute of audio with my microphone": 60,
         "record the sound": 10, "take sound for 10 seconds and send me": 10, "record audio from my laptop": 10, "record sound of 20 seconds from the laptop": 20, "record sound with my laptop": 10}
for words, length in list(VIDEO.items()) + list(SOUND.items()):
    wanted = "video" if words in VIDEO else "sound"
    assert phone_files.parse(words, remote=True) == (wanted, str(length)), (words, phone_files.parse(words, remote=True))
    if " and send " in words:                              # tools.py splits these; the bot reads the whole message first
        continue
    got = tools.quick_reply(words, remote=True)
    assert got and got[1] == [{"type": "telegram", "do": wanted, "query": str(length)}], (words, got)
    assert not phone_files.parse(words) or phone_files.parse(words)[0] not in ("video", "sound"), words          # not by voice at the laptop
for words in ("record a note", "record a voice message saying hi", "film music", "play the video", "record my screen", "record a video of my screen",
              "record a video without sound", "send me the video from my trip", "send me the 30 second video", "send me the video from my camera", "send me the 5 minute video to my phone",
              "send me the 10 second audio recording", "send me the 10 second sound", "make me a video", "make a clip", "send me a video", "record for 10 seconds", "how do I film a video",
              "remind me to film a 5 second video", "don't film", "note buy milk and film a 5 second video", "film a 5 second video and send it to Anna",
              "take the video from my laptop and send it to me", "take the audio from my laptop and send it to me", "send me a video from my laptop", "send me a 5 minute video from my laptop",
              "take a video from my trip", "take a video of my screen", "take the sound down", "send me a short video", "film my trip", "take a video of my sister", "record a video from youtube",
              "do not record the sound", "send me a sound recording", "film a 5 second video and send it to me and set the volume to 20"):
    got = tools.quick_reply(words, remote=True)
    assert phone_files.parse(words, remote=True) is None or phone_files.parse(words, remote=True)[0] == "send_file", words
    assert not got or not any(a.get("do") in ("video", "sound") for a in got[1]), (words, got)
assert phone_files.parse("send me the video from my trip", remote=True)[0] == "send_file"
for words, length in (("5", 5), ("10s", 10), ("10 seconds", 10), ("5-second", 5), ("forty-five seconds", 45), ("10seconds", 10), ("2min", 120), ("a minute", 60), ("one minute", 60), ("half a minute", 30),
                      ("a minute and a half", 90), ("2 minutes", 120), ("1 minute and 20 seconds", 80), ("0", 0), ("90", 90), ("10 Seconds.", 10),
                      ("loud", None), ("", None), ("5 hours of it", None), ("-5", None)):
    assert phone_files.seconds(words) == length, (words, phone_files.seconds(words))
assert phone_files.seconds("9" * 500) > 60 and phone_files.seconds("9" * 500 + " seconds") > 60

print("test_video ok")
