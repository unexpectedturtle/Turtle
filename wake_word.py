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


class WakeWordDetector:
    def __init__(self, threshold=config.WAKE_THRESHOLD):
        from openwakeword.model import Model

        if not config.WAKE_MODEL.exists():
            raise FileNotFoundError(
                f"No wake word model at {config.WAKE_MODEL}. Run:  python train_wake_word.py")
        self.threshold = threshold
        self.model = Model(
            wakeword_models=[str(config.WAKE_MODEL)],
            inference_framework="onnx",
            melspec_model_path=str(config.OWW_MELSPEC),
            embedding_model_path=str(config.OWW_EMBEDDING),
        )
        self.name = next(iter(self.model.models))  # "hey_turtle"
        self.hits = 0
        self.loud = deque(maxlen=25)      # how strong the last 2 seconds were
        self.around = deque(maxlen=50)    # the last 4 seconds, to notice a steady sound

    def process(self, frame) -> bool:
        """Feed one 80 ms frame. Returns True when "Hey Turtle" is heard."""
        score = self.model.predict(frame)[self.name]
        self.peak = max(getattr(self, "peak", 0.0), score)  # for the diagnostics in the log
        self.loud.append(strength(frame))
        self.around.append(self.loud[-1])
        # Require two frames in a row above the threshold: fewer accidental wake-ups.
        self.hits = self.hits + 1 if score >= self.threshold and self.someone_spoke() else 0
        if self.hits >= 2:
            self.reset()
            return True
        return False

    def someone_spoke(self) -> bool:
        """
        The model can score silence, or the hum of a fan, as high as 1.0. So a score only counts if
        something in the last 2 seconds stood out. Speech, music and an alarm have gaps; a fan doesn't.
        """
        steady = float(np.percentile(self.around, 20))
        return max(self.loud) >= max(QUIET, STANDS_OUT * steady)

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
