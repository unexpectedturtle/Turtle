"""
Listener test without a microphone: Piper speaks a question, a fake microphone plays it
(with silence before and after), and we check that voice activity detection cuts it
correctly and Whisper transcribes it.

Run:  python tests/test_listener.py
"""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import queue
import sys
import time
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402

if not (config.PIPER_DIR / "en_US-ryan-high.onnx.json").exists():
    print("skipped: the voice models are not downloaded on this computer")
    raise SystemExit(0)
from listener import Transcriber, record_utterance  # noqa: E402


class FakeMic:
    """Pretends to be audio.Microphone, playing back prepared audio."""

    def __init__(self, audio):
        self.frames = queue.Queue()
        for start in range(0, len(audio) - config.FRAME_SAMPLES, config.FRAME_SAMPLES):
            self.frames.put(audio[start:start + config.FRAME_SAMPLES])

    def read(self, timeout=1.0):
        try:
            return self.frames.get_nowait()
        except queue.Empty:
            return np.zeros(config.FRAME_SAMPLES, np.int16)


def speak(text, voice_name="en_US-ryan-high"):
    from piper_tts import PiperVoice
    voice = PiperVoice.load(str(config.PIPER_DIR / f"{voice_name}.onnx"))
    audio = np.concatenate([c.audio_int16_array for c in voice.synthesize(text)]).astype(np.float32)
    return resample_poly(audio, config.SAMPLE_RATE, voice.config.sample_rate)


def main():
    transcriber = Transcriber()
    rng = np.random.default_rng(1)
    for question in ["What's the weather like in London today?",
                     "Remind me to call my mom in ten minutes.",
                     "Open Notion please."]:
        speech = speak(question) * 0.5
        silence = lambda s: rng.standard_normal(int(s * config.SAMPLE_RATE)) * 60  # noqa: E731
        audio = np.concatenate([silence(1.0), speech, silence(2.5)]).astype(np.int16)
        recorded = record_utterance(FakeMic(audio), timeout=5)
        assert recorded is not None, "VAD never heard speech"
        started = time.time()
        text = transcriber.transcribe(recorded)
        print(f"said: {question!r}\n  heard {len(recorded) / config.SAMPLE_RATE:.1f}s -> {text!r} "
              f"({time.time() - started:.1f}s)")
    # Music (here: someone else's voice, quieter than yours, never stopping) must not keep Turtle listening.
    speech = speak("Open Notion please.") * 0.5
    song = speak("la la la, we are singing all night long, and the music never ever stops. " * 6, "en_GB-alan-medium")
    for level in (0.06, 0.12):
        music = np.resize(song, int(25 * config.SAMPLE_RATE)) * level
        audio = music.copy()
        audio[config.SAMPLE_RATE:config.SAMPLE_RATE + len(speech)] += speech
        recorded = record_utterance(FakeMic(audio.astype(np.int16)), timeout=5)
        seconds, limit = len(recorded) / config.SAMPLE_RATE, len(speech) / config.SAMPLE_RATE + 2.5
        print(f"with music at {level}: listened {seconds:.1f}s")
        assert seconds < limit, f"kept listening to the music: {seconds:.1f}s"
        heard = transcriber.transcribe(recorded)
        print("  heard:", repr(heard))
        assert level > 0.1 or "notion" in heard.lower()

    print("Silence only ->", record_utterance(FakeMic(np.zeros(16000 * 3, np.int16)), timeout=2))


if __name__ == "__main__":
    main()
