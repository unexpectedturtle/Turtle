"""
The whole wake-up decision, with the real code: wake model + speech recognition + your voice.
Uses your own recordings if you have taught Turtle your voice (they stay on this computer).

Run:  python tests/test_wake_check.py
"""

import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: F401,E402
import numpy as np  # noqa: E402

import compat  # noqa: F401,E402
import config  # noqa: E402
import main  # noqa: E402
from listener import Transcriber  # noqa: E402
from wake_word import WakeWordDetector  # noqa: E402

F, SR = config.FRAME_SAMPLES, config.SAMPLE_RATE
SAMPLES = ROOT / "data" / "wake_samples"


def read(path):
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def woke(turtle, audio):
    """Play this sound to Turtle's ears: how often does it wake?"""
    turtle.detector.reset()
    turtle.detector.loud.clear()
    recent, count = [], 0
    for a in range(0, len(audio) - F, F):
        recent = (recent + [audio[a:a + F]])[-30:]
        if turtle.detector.process(audio[a:a + F]) and turtle.really_said_hey_turtle(recent):
            count += 1
            recent = []
    return count


turtle = main.Assistant.__new__(main.Assistant)
turtle.transcriber, turtle.voice_id = Transcriber(), None
rng = np.random.default_rng(5)
quiet = rng.normal(0, 25, SR * 2).astype(np.int16)

# Near-silence must never wake it, even though the model itself sometimes scores it as 1.0.
turtle.detector = WakeWordDetector(threshold=0.3)
for level in (0, 2, 8, 25):
    assert woke(turtle, rng.normal(0, level, SR * 20).astype(np.int16)) == 0, f"woke up in silence ({level})"
print("silence: never wakes")

clips = sorted((SAMPLES / "positive").glob("*.wav"))
if not clips:
    print("(no recordings of your voice yet: skipped the rest)")
    sys.exit(0)

import speaker  # noqa: E402

turtle.voice_id = speaker.VoiceID()
turtle.voice_id.enroll_from_folder(SAMPLES / "positive")
talk = read(next((SAMPLES / "negative").glob("*.wav")))
for threshold in (0.9, 0.8, 0.7):
    turtle.detector = WakeWordDetector(threshold=threshold)
    calls = sum(woke(turtle, np.concatenate([lead, read(c), quiet])) > 0
                for i, c in enumerate(clips) for lead in (quiet, talk[i * SR:(i + 2) * SR]))
    print(f"threshold {threshold}: woke for {calls}/{2 * len(clips)} of your calls, "
          f"{woke(turtle, talk)} times while you just talked")
    if threshold == 0.9:
        assert calls >= 1.4 * len(clips), "Turtle misses too many of your calls"
