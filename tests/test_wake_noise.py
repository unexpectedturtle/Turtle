"""
A fan, typing or mouse clicks must not keep Turtle busy checking whether you called, and "Hey Turtle"
must still be noticed over them. Uses the real wake model and computer voices.
"""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compat  # noqa: F401,E402
import config  # noqa: E402

if not (config.WAKE_MODEL.exists() and (config.PIPER_DIR / "en_US-libritts_r-medium.onnx").exists()):
    print("skipped: the wake word and voice models are not downloaded on this computer")
    raise SystemExit(0)
PARTS = ("steady", "clicks", "calls pink brown", "calls hum white", "calls typing")
if len(sys.argv) == 1:                                    # the parts don't need each other: side by side they take a third of the time
    jobs = [subprocess.Popen([sys.executable, __file__, *part.split()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for part in PARTS]
    results = [(part, job.communicate()[0], job.returncode) for part, job in zip(PARTS, jobs)]
    for part, output, code in results:
        print(output.strip())
    bad = [part for part, _, code in results if code]
    assert not bad, bad
    print("wake word in noise: ok")
    raise SystemExit(0)
part, only = sys.argv[1], sys.argv[2:]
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


def typing(seconds, every, loud):
    """Two short clicks for each key, not quite regular. every: seconds between keys."""
    sound, t = rng.normal(0, 6, int(SR * seconds)), 0.3
    while t < seconds - 0.3:
        for later, share in ((0, 1.0), (rng.uniform(0.05, 0.1), 0.6)):
            n, start = int(SR * rng.uniform(0.01, 0.05)), int((t + later) * SR)
            sound[start:start + n] += rng.standard_normal(n) * np.exp(-np.arange(n) / (n / 5)) * loud * share * rng.uniform(0.5, 1.2)
        t += every * (0.4 + 0.6 * rng.exponential())
    return sound


def checks(sound) -> list:
    """The moments (in seconds) at which the detector thinks it heard its name."""
    sound = np.clip(sound, -32768, 32767).astype(np.int16)
    detector.reset()
    detector.around.clear()
    return [i / SR for i in range(0, len(sound) - F, F) if detector.process(sound[i:i + F])]


# ---- nobody says anything. When the sound begins it may be checked for three seconds; after that never again
if part == 'steady':
    for kind in ("white", "pink", "brown", "hum"):
        for wanted in (100, 300, 1000, 5000):
            found = checks(np.concatenate([steady("pink", 4, 6), steady(kind, 10, wanted)]))
            assert not [t for t in found if t > 4 + 4], (kind, wanted, found)
            assert len(found) <= 8, (kind, wanted, found)
    print("a steady sound: checked at most when it begins")

# ---- somebody types or clicks, or breathes close to the microphone
if part == 'clicks':
    for name, sound in (("mouse", typing(30, 2, 4000)), ("typing", typing(30, 0.14, 3000)), ("soft typing", typing(30, 0.14, 900)),
                        ("breath", steady("pink", 30, 500) * np.clip(np.sin(np.arange(30 * SR) / SR * np.pi / 2), 0, 1) ** 2)):
        assert len(checks(sound)) <= 2, (name, checks(sound))
    print("typing, clicks and breath: ignored")

# ---- "Hey Turtle" over that sound, also in a very loud place where everybody shouts
if part == 'calls':
    voices, heard, extra = tw.Voices(), {}, 0
    for speaker in range(870, 875):
        name = voices.say("Hey Turtle.", rng, speaker=speaker) * 32767
        name *= 1700 / np.percentile([strength(name[i:i + F]) for i in range(0, len(name) - F, F)], 90)
        for kind, noise, voice in (("pink", 6, 1), ("brown", 200, 1), ("hum", 300, 1), ("pink", 400, 1), ("white", 1500, 4), ("typing", 1200, 1)):
            if kind not in only:
                continue
            seconds = 8 + len(name) / SR + 1.5
            sound = typing(seconds, 0.2, noise) if kind == "typing" else steady(kind, seconds, noise)
            sound[8 * SR:8 * SR + len(name)] += name * voice
            found = checks(sound)
            heard.setdefault((kind, noise), []).append(any(8 < t < 8 + len(name) / SR + 1.2 for t in found))
            extra += sum(t <= 8 for t in found)
    calls = [ok for group in heard.values() for ok in group]
    print(f"noticed {sum(calls)} of {len(calls)} calls over a steady sound, {extra} needless checks before them")
    assert all(sum(group) >= 3 for group in heard.values()) and sum(calls) >= 0.8 * len(calls), heard
    assert extra <= len(calls) / 4, extra
