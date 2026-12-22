"""
Stream test for the wake word: builds a few minutes of fake "room audio" from voices
the model never trained on (other sentences + some "Hey Turtle"s), feeds it through
the detector 80 ms at a time, and counts hits and false alarms.

Run:  python tests/test_wake_stream.py
"""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compat  # noqa: F401,E402
import config  # noqa: E402
import train_wake_word as tw  # noqa: E402
from wake_word import WakeWordDetector  # noqa: E402

SR = config.SAMPLE_RATE


def build_stream(rng, n_positive=25, n_negative=120):
    voices = tw.Voices()
    sentences = tw.make_sentences(n_negative, rng) + tw.CONFUSABLE
    rng.shuffle(sentences)
    pieces, truth, cursor = [], [], 0
    positive_slots = set(rng.choice(len(sentences), n_positive, replace=False))
    for i, text in enumerate(sentences):
        speaker = int(rng.integers(800, 904))           # held-out speakers only
        is_pos = i in positive_slots
        audio = voices.say(rng.choice(tw.POSITIVE_TEXTS) if is_pos else text, rng, speaker=speaker)
        gap = np.zeros(int(rng.uniform(0.4, 1.5) * SR), np.float32)
        piece = np.concatenate([audio, gap])
        if is_pos:
            truth.append((cursor + len(audio)) / SR)     # time the phrase ends
        pieces.append(piece)
        cursor += len(piece)
    stream = np.concatenate(pieces)
    # One continuous noisy "room" over the whole stream.
    stream = tw.add_reverb(stream, rng) if rng.random() < 0.5 else stream
    room = tw.noise("pink", len(stream), rng) * 0.01
    stream = stream * 0.4 + room
    return np.clip(stream * 32767, -32768, 32767).astype(np.int16), truth


def main():
    rng = np.random.default_rng(7)
    stream, truth = build_stream(rng)
    detector = WakeWordDetector()
    detections = []
    for start in range(0, len(stream) - config.FRAME_SAMPLES, config.FRAME_SAMPLES):
        if detector.process(stream[start:start + config.FRAME_SAMPLES]):
            detections.append(start / SR)
    hits = sum(any(-0.4 <= d - t <= 1.2 for d in detections) for t in truth)
    false_alarms = sum(not any(-0.4 <= d - t <= 1.2 for t in truth) for d in detections)
    minutes = len(stream) / SR / 60
    print(f"{minutes:.1f} min of audio, {len(truth)} 'Hey Turtle's")
    print(f"woke up for {hits}/{len(truth)} ({hits / len(truth):.0%}), "
          f"false wake-ups: {false_alarms} ({false_alarms / minutes:.2f} per minute of talking)")


if __name__ == "__main__":
    main()
