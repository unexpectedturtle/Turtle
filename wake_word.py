"""
wake_word.py - listens for "Hey Turtle" using openWakeWord.

openWakeWord turns each 80 ms of audio into numbers ("features") and our custom model
(models/openwakeword/hey_turtle.onnx, made by train_wake_word.py) gives a score from
0 to 1: how sure it is that you just said "Hey Turtle".

Test it on its own:   python wake_word.py
"""

from collections import deque

import numpy as np

import compat  # noqa: F401  (must come before openwakeword)
import config
from audio import strength

QUIET = 82       # nobody is talking below this (a voice is usually 400 to 6000)
STANDS_OUT = 2   # a voice is at least this many times stronger than a steady sound around you, like a fan
VOICED = 0.22    # a voice is more regular than this; typing, clicks and breath are not (see pitch)
NOISY = 500      # a vacuum cleaner this strong hides the pitch of a voice, so then it isn't asked for

_LAGS = np.arange(40, 267)               # 400 down to 60 Hz: how high or low people speak
_OFF_VOICE = np.fft.rfftfreq(4096, 1 / config.SAMPLE_RATE)
_OFF_VOICE = (_OFF_VOICE < 80) | (_OFF_VOICE > 4000)


def pitch(frame) -> float:
    """How regular a sound is at the pitch of a voice: 0 (a click, a hiss) to 1 (a pure tone). Takes 0.2 ms."""
    sound = frame.astype(np.float32)
    spectrum = np.abs(np.fft.rfft(sound - sound.mean(), 4096))
    spectrum[_OFF_VOICE] = 0
    same = np.fft.irfft(spectrum)              # how much the sound looks like itself, a little later
    return float((same[_LAGS] / (1 - _LAGS / len(sound))).max() / same[0]) if same[0] > 0 else 0.0


class WakeWordDetector:
    def __init__(self, threshold=None):
        from openwakeword.model import Model

        if not config.WAKE_MODEL.exists():
            raise FileNotFoundError(
                f"No wake word model at {config.WAKE_MODEL}. Run:  python train_wake_word.py")
        self.threshold = config.WAKE_THRESHOLD if threshold is None else threshold          # the setting of now, not of the start
        self.model = Model(
            wakeword_models=[str(config.WAKE_MODEL)],
            inference_framework="onnx",
            melspec_model_path=str(config.OWW_MELSPEC),
            embedding_model_path=str(config.OWW_EMBEDDING),
        )
        self.name = next(iter(self.model.models))  # "hey_turtle"
        self.hits = 0
        self.loud = deque(maxlen=25)      # the last 2 seconds: (how strong, does it sound like a voice)
        self.around = deque(maxlen=50)    # the last 4 seconds, to notice a steady sound

    def process(self, frame) -> bool:
        """Feed one 80 ms frame. Returns True when "Hey Turtle" is heard."""
        score = self.model.predict(frame)[self.name]
        self.peak = max(getattr(self, "peak", 0.0), score)  # for the diagnostics in the log
        level = strength(frame)
        self.loud.append((level, level >= QUIET and pitch(frame) >= VOICED))
        self.around.append(level)
        # Require two frames in a row above the threshold: fewer accidental wake-ups.
        self.hits = self.hits + 1 if score >= self.threshold and self.someone_spoke() else 0
        if self.hits >= 2:
            self.reset()
            return True
        return False

    def someone_spoke(self) -> bool:
        """
        The model can score silence, a fan or typing as high as 1.0. So a score only counts if something
        in the last 2 seconds stood out (speech, music and an alarm have gaps; a fan doesn't) and had
        the pitch of a voice (typing doesn't).
        """
        steady, middle = np.percentile(self.around, (20, 60))
        hidden = steady > NOISY and middle < 1.5 * steady       # loud and even, unlike fast typing
        return any(voice or hidden for level, voice in self.loud if level >= max(QUIET, STANDS_OUT * steady))

    def last_score(self) -> float:
        buffer = self.model.prediction_buffer[self.name]
        return float(buffer[-1]) if buffer else 0.0

    def reset(self):
        """Forget recent audio so the same "Hey Turtle" doesn't trigger twice."""
        self.model.reset()
        self.hits = 0
        self.loud.clear()          # or silence right after talking would count as "someone spoke"


if __name__ == "__main__":
    from audio import Microphone

    detector = WakeWordDetector()
    mic = Microphone()
    mic.start()
    print("Listening... say 'Hey Turtle'  (Ctrl+C to stop)")
    try:
        while True:
            frame = mic.read()
            if frame is not None and detector.process(frame):
                print("I'm awake!")
    except KeyboardInterrupt:
        mic.stop()
