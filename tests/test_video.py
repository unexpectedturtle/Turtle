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
        size = film.streams.video[0].width, film.streams.video[0].height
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
print("test_video ok")
