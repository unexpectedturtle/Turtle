"""
End-to-end test with no microphone and no sound: a fake microphone "plays" a recording
of someone saying "Hey Turtle... what time is it? ... remind me to stretch in five
minutes", in real time. The real wake word, listener, brain and tools run on it, and
Turtle's voice is sent to a silent fake speaker.

Run:  python tests/test_end_to_end.py
"""

import logging
import sys
import time
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: F401,E402  (must come before any Turtle module)
import config as _config
if not (_config.PIPER_DIR / "en_US-ryan-high.onnx.json").exists():
    print("skipped: the voice models are not downloaded on this computer")
    raise SystemExit(0)
import compat  # noqa: F401,E402
import config  # noqa: E402
config.ONLY_MY_VOICE = False   # the test uses a synthetic voice, not yours
config.GREET_ON_WAKE = False


class RealTimeFakeMic:
    """Gives out frames at the same pace a real microphone would (one per 80 ms)."""

    def __init__(self, audio):
        self.audio = audio
        self.started = time.time()
        self.next_index = 0

    def _now_index(self):
        return int((time.time() - self.started) * config.SAMPLE_RATE / config.FRAME_SAMPLES)

    def start(self):
        self.started = time.time()

    def read(self, timeout=1.0):
        while self.next_index >= self._now_index():
            if timeout == 0:                 # like the real microphone: nothing new yet
                return None
            time.sleep(0.01)
        start = self.next_index * config.FRAME_SAMPLES
        self.next_index += 1
        frame = self.audio[start:start + config.FRAME_SAMPLES]
        if len(frame) < config.FRAME_SAMPLES:
            frame = np.zeros(config.FRAME_SAMPLES, np.int16)
        return frame

    def clear(self):
        self.next_index = max(self.next_index, self._now_index())


class SilentSpeaker:
    """Stands in for sounddevice.OutputStream: takes audio as fast as real speakers would."""

    def __init__(self, samplerate=22050, **kwargs):
        self.rate = samplerate

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def write(self, block):
        time.sleep(len(block) / self.rate)


class Recorder:
    """Stands in for a Qt signal: remembers everything sent to it."""

    def __init__(self, name, log):
        self.name, self.log = name, log

    def emit(self, *args):
        self.log.append((self.name, args))


TALK = [2.0, "Hey Turtle", 2.0, "What time is it?",
        10.0,                            # like a real person: wait until Turtle has answered (slower while other tests run)
        "Turtle, remind me to stretch in five minutes.", 14.0]


def build_audio(talk):
    from piper_tts import PiperVoice
    voice = PiperVoice.load(str(config.PIPER_DIR / "en_US-ryan-high.onnx"))

    def say(text):
        audio = np.concatenate([c.audio_int16_array for c in voice.synthesize(text)]).astype(np.float32)
        return resample_poly(audio, config.SAMPLE_RATE, voice.config.sample_rate) * 0.6

    rng = np.random.default_rng(0)
    quiet = lambda s: rng.standard_normal(int(s * config.SAMPLE_RATE)) * 40  # noqa: E731
    parts = [say(part) if isinstance(part, str) else quiet(part) for part in talk]
    return np.clip(np.concatenate(parts), -32768, 32767).astype(np.int16)


def main(talk=TALK, heard="time", reminder="stretch"):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    for noisy in ("ddgs", "primp", "httpx2", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    import audio
    import main as turtle_main
    import tools
    import voice

    voice.sd.OutputStream = SilentSpeaker
    voice.play_chime = lambda kind="wake": None
    sound = build_audio(talk)
    audio.Microphone = lambda *a, **k: RealTimeFakeMic(sound)
    config.REMINDERS_FILE = config.DATA_DIR / "test_e2e_reminders.json"
    tools.Reminders.__init__.__defaults__ = (config.REMINDERS_FILE,)

    events = []

    class Bridge:
        state = Recorder("state", events)
        level = Recorder("level", events)
        caption = Recorder("caption", events)
        status = Recorder("status", events)
        notify = Recorder("notify", events)

    assistant = turtle_main.Assistant(Bridge())
    assistant.load()
    assistant.mic.start()
    assistant.start_time = time.time()
    import threading
    threading.Thread(target=assistant.loop, daemon=True).start()
    time.sleep(len(sound) / config.SAMPLE_RATE + 2)
    assistant.stop()

    captions = [args for name, args in events if name == "caption" and any(args)]
    states = [args[0] for name, args in events if name == "state"]
    print("\nStates:", " -> ".join(dict.fromkeys(states)))
    for you, turtle in captions:
        if you:
            print(f"  heard : {you}")
        if turtle:
            print(f"  turtle: {turtle}")
    print("Reminders saved:", assistant.reminders.describe())
    ok = any(heard in (you or "").lower() for you, _ in captions) and reminder in assistant.reminders.describe().lower()
    config.REMINDERS_FILE.unlink(missing_ok=True)
    print("\nPASSED" if ok else "\nFAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
