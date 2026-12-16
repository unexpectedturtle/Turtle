"""
wake_word.py - listens for "Hey Turtle" using openWakeWord.

openWakeWord turns each 80 ms of audio into numbers ("features") and our custom model
(models/openwakeword/hey_turtle.onnx, made by train_wake_word.py) gives a score from
0 to 1: how sure it is that you just said "Hey Turtle".

Test it on its own:   python wake_word.py
"""

import compat  # noqa: F401  (must come before openwakeword)
import config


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

    def process(self, frame) -> bool:
        """Feed one 80 ms frame. Returns True when "Hey Turtle" is heard."""
        score = self.model.predict(frame)[self.name]
        self.peak = max(getattr(self, "peak", 0.0), score)  # for the diagnostics in the log
        # Require two frames in a row above the threshold: fewer accidental wake-ups.
        self.hits = self.hits + 1 if score >= self.threshold else 0
        if self.hits >= 2:
            self.reset()
            return True
        return False

    def last_score(self) -> float:
        buffer = self.model.prediction_buffer[self.name]
        return float(buffer[-1]) if buffer else 0.0

    def reset(self):
        """Forget recent audio so the same "Hey Turtle" doesn't trigger twice."""
        self.model.reset()
        self.hits = 0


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
