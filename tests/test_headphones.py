"""Headphones that are pulled out while Turtle talks or rings. The sound library can wait for them for ever: Turtle must not, or no alarm
would ring again. No sound is played here. Run: .venv/Scripts/python.exe tests/test_headphones.py"""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)
import threading
import time
import types

import numpy as np

import audio
import voice

voice.STUCK = 0.3
made = []


class Headphones:
    """They take some blocks of sound and are then pulled out. wakes: ending the stream makes the waiting write give up."""
    def __init__(self, blocks=3, wakes=True, **_):
        self.blocks, self.wakes, self.written, self.waiting, self.ended = blocks, wakes, 0, threading.Event(), []
        made.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.ended.append("closed")

    def abort(self):
        self.ended.append("abort")
        if self.wakes:
            self.waiting.set()

    def write(self, block):
        if self.written >= self.blocks:
            self.waiting.wait()                          # as the real library does: without an end
            raise OSError("the device is gone")
        self.written += 1


def talker(*streams):
    """A voice whose speakers are these streams, one after the other."""
    made.clear()
    coming = list(streams)
    voice.sd = types.SimpleNamespace(OutputStream=lambda **_: coming.pop(0)())
    one = voice.Voice.__new__(voice.Voice)
    one._stop, one.speaking, one.closed, one.settings, one.sample_rate = threading.Event(), False, False, None, 22050
    one.piper = types.SimpleNamespace(synthesize=lambda text, settings: [types.SimpleNamespace(audio_int16_array=np.zeros(22050, np.int16))])
    one.renewed = []
    one.renew = lambda: one.renewed.append(1) or True
    return one


def within(seconds, job):
    begun = time.monotonic()
    try:
        job()
        said = ""
    except Exception as error:
        said = type(error).__name__
    assert time.monotonic() - begun < seconds, f"it took {time.monotonic() - begun:.1f} s"
    return said


def still_there():
    return [thread for thread in audio.stuck if thread.is_alive()]


real_sd = voice.sd
# ---- a sentence: Turtle gives up, and can speak and ring again
one = talker(Headphones, lambda: Headphones(10 ** 6))
assert within(3, lambda: one.speak("Hello there.")) == "SpeakersGone" and not one.speaking
assert made[0].ended == ["abort", "closed"], made[0].ended
assert not still_there()
assert within(3, lambda: one.speak("Hello there.")) == "" and made[1].written > 10 and made[1].ended == ["closed"]

# ---- an alarm goes on, on the speakers that are there now
one = talker(Headphones, lambda: Headphones(10 ** 6))
levels = []
assert within(5, lambda: one.ring(on_level=lambda level: levels.append(level) or len(made) == 2 and made[1].written >= 20 and one.stop(), seconds=600)) == ""
assert one.renewed == [1] and made[1].written >= 20 and one.stopped and not one.speaking

# ---- "stop" is never lost: not while it waits, and not between the two speakers. The hotkey asks whether Turtle is speaking.
one = talker(Headphones, lambda: Headphones(10 ** 6))
speaking = []
one.renew = lambda: speaking.append(one.speaking) or one.stop() or True
within(3, lambda: one.ring(seconds=600))
assert speaking == [True] and not one.speaking
one = talker(Headphones, lambda: Headphones(10 ** 6))
one.renew = lambda: one.stop() or True
within(3, lambda: one.ring(seconds=600))
assert one.stopped and (len(made) == 1 or made[1].written <= 1)

# ---- nothing helps: the alarm fails in the end, so that your phone is told
one = talker(*[Headphones] * 9)
assert within(8, lambda: one.ring(seconds=600)) == "SpeakersGone" and not one.speaking and len(made) <= 4
one = talker(Headphones)
one.renew = None
assert within(3, lambda: one.ring(seconds=600)) == "SpeakersGone"

# ---- they never come back: the sound library is not closed while something still waits inside it, because that could end Turtle
one = talker(lambda: Headphones(wakes=False))
assert within(3, lambda: one.speak("Hello there.")) == "SpeakersGone"
assert len(still_there()) == 1 and made[0].ended == ["abort"], made[0].ended
calls = []
real_audio, audio.sd = audio.sd, types.SimpleNamespace(_terminate=lambda: calls.append("close"), _initialize=lambda: calls.append("open"))
microphone = audio.Microphone.__new__(audio.Microphone)
microphone.stop, microphone.start = lambda: calls.append("mic off"), lambda: calls.append("mic on")
microphone.restart()
assert calls == ["mic off", "mic on"], calls
made[0].waiting.set()                                    # it gave up after all
for _ in range(100):
    if not still_there():
        break
    time.sleep(0.02)
assert not still_there()
calls.clear()
microphone.restart()
assert calls == ["mic off", "close", "open", "mic on"], calls
audio.sd = real_audio

# ---- ending the stream gets stuck itself: nothing else is done to it
one = talker(Headphones)
hold = threading.Event()
Headphones.abort, real_abort = lambda self: (self.waiting.set(), self.ended.append("abort"), hold.wait()), Headphones.abort
assert within(3, lambda: one.speak("Hello there.")) == "SpeakersGone" and made[0].ended == ["abort"] and still_there()
hold.set()
Headphones.abort = real_abort
time.sleep(0.1)
assert not still_there()

# ---- the beep
talker(lambda: Headphones(0))
assert within(3, voice.play_chime) == "" and made[0].ended == ["abort", "closed"] and not still_there()      # so the next alarm can look for other speakers
talker(lambda: Headphones(10))
assert within(3, voice.play_chime) == "" and made[0].written and made[0].ended == ["closed"]
talker()                                                 # none at all: a beep isn't worth stopping for
assert within(3, voice.play_chime) == ""
voice.sd = real_sd
print("headphones pulled out: ok")
