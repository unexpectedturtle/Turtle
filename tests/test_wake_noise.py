"""
A steady sound (a fan, a hum, an open window) must not keep Turtle busy checking whether you called,
and "Hey Turtle" must still be noticed over it. Uses the real wake model and computer voices.
"""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compat  # noqa: F401,E402
import config  # noqa: E402
import train_wake_word as tw  # noqa: E402
from audio import strength  # noqa: E402
from wake_word import WakeWordDetector  # noqa: E402

F, SR = config.FRAME_SAMPLES, config.SAMPLE_RATE
rng = np.random.default_rng(11)
detector = WakeWordDetector()


def steady(kind, seconds, wanted):
    """A sound that goes on and on, this strong (a voice near the laptop is about 1700)."""
    n = int(SR * seconds)
    if kind == "hum":
        t = np.arange(n) / SR
        sound = sum(np.sin(2 * np.pi * 50 * k * t + rng.uniform(0, 6)) / k for k in range(1, 8))
    else:
        sound = tw.noise(kind, n, rng)
    return sound / np.sqrt(np.mean(sound ** 2)) * wanted


def checks(sound) -> list:
    """The moments (in seconds) at which the detector thinks it heard its name."""
    sound = np.clip(sound, -32768, 32767).astype(np.int16)
    detector.reset()
    detector.around.clear()
    return [i / SR for i in range(0, len(sound) - F, F) if detector.process(sound[i:i + F])]


# ---- nobody says anything. When the sound begins it may be checked for three seconds; after that never again
for kind in ("white", "pink", "brown", "hum"):
    for wanted in (100, 300, 1000, 5000):
        found = checks(np.concatenate([steady("pink", 4, 6), steady(kind, 10, wanted)]))
        assert not [t for t in found if t > 4 + 4], (kind, wanted, found)
        assert len(found) <= 8, (kind, wanted, found)
print("a steady sound: checked at most when it begins")

# ---- "Hey Turtle" over that sound, also in a very loud place where everybody shouts
voices, heard, extra = tw.Voices(), {}, 0
for speaker in range(870, 875):
    name = voices.say("Hey Turtle.", rng, speaker=speaker) * 32767
    name *= 1700 / np.percentile([strength(name[i:i + F]) for i in range(0, len(name) - F, F)], 90)
    for kind, noise, voice in (("pink", 6, 1), ("brown", 200, 1), ("hum", 300, 1), ("pink", 400, 1), ("white", 1500, 4)):
        sound = steady(kind, 8 + len(name) / SR + 1.5, noise)
        sound[8 * SR:8 * SR + len(name)] += name * voice
        found = checks(sound)
        heard.setdefault((kind, noise), []).append(any(8 < t < 8 + len(name) / SR + 1.2 for t in found))
        extra += sum(t <= 8 for t in found)
calls = [ok for group in heard.values() for ok in group]
print(f"noticed {sum(calls)} of {len(calls)} calls over a steady sound, {extra} needless checks before them")
assert all(sum(group) >= 3 for group in heard.values()) and sum(calls) >= 0.8 * len(calls), heard
assert extra <= len(calls) / 4, extra
print("wake word in noise: ok")
