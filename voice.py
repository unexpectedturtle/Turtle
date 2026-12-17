"""
voice.py - Turtle's voice, using Piper (free, offline text-to-speech).

To start talking fast, one thread turns text into audio sentence by sentence while
another thread plays it. While playing, we measure how loud each slice of audio is
and report it, so the orb can "move with the voice".

Test it on its own:   python voice.py "Hello, I am Turtle."
"""

import queue
import re
import sys
import threading

import numpy as np
import sounddevice as sd

import config

BLOCK = 1024  # samples played at a time (~46 ms): small enough for a smooth orb


def clean_for_speech(text: str) -> str:
    """Remove things that sound silly when read aloud (markdown, links, emojis)."""
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#>|~\[\]]", "", text)
    text = re.sub(r"[^\x00-ɏ‘-”.,!?;:'\"()%&$-]", "", text)  # emojis & symbols
    return re.sub(r"\s+", " ", text).strip()


class Voice:
    def __init__(self, voice_name=None, rate=None):
        self._stop = threading.Event()
        self.speaking = False
        self.load(voice_name or config.PIPER_VOICE, rate or config.SPEAKING_RATE)

    def load(self, voice_name, rate):
        """Load a voice (also used to switch voice from the Settings window without restarting)."""
        from piper_tts import PiperVoice, SynthesisConfig

        path = config.PIPER_DIR / f"{voice_name}.onnx"
        if not path.exists():
            raise FileNotFoundError(f"Piper voice not found: {path}. Run:  python setup_models.py")
        piper = PiperVoice.load(str(path))
        self.sample_rate = piper.config.sample_rate
        self.settings = SynthesisConfig(length_scale=rate)
        self.piper = piper

    def stop(self):
        """Interrupt Turtle mid-sentence."""
        self._stop.set()

    def speak(self, text, on_level=None):
        """Say `text` out loud. Blocks until finished (or stopped)."""
        text = clean_for_speech(text)
        if not text:
            return
        self._stop.clear()
        self.speaking = True
        audio_queue = queue.Queue(maxsize=8)

        def synthesize():
            try:
                for chunk in self.piper.synthesize(text, self.settings):  # one chunk per sentence
                    if self._stop.is_set():
                        break
                    audio_queue.put(chunk.audio_int16_array)
            finally:
                audio_queue.put(None)  # "no more audio"

        threading.Thread(target=synthesize, daemon=True).start()
        try:
            with sd.OutputStream(samplerate=self.sample_rate, channels=1, dtype="int16") as stream:
                while (audio := audio_queue.get()) is not None:
                    gap = np.zeros(int(self.sample_rate * 0.12), np.int16)  # breath between sentences
                    audio = np.concatenate([audio, gap])
                    for start in range(0, len(audio), BLOCK):
                        if self._stop.is_set():
                            break
                        block = audio[start:start + BLOCK]
                        if config.SPEAKING_VOLUME < 0.999:
                            block = (block.astype(np.float32) * config.SPEAKING_VOLUME).astype(np.int16)
                        if on_level:
                            rms = np.sqrt(np.mean((block.astype(np.float32) / 32768) ** 2))
                            on_level(float(min(1.0, rms * 3)))
                        stream.write(block)  # waits until the speakers need more audio
                    if self._stop.is_set():
                        break
        finally:
            self.speaking = False
            if on_level:
                on_level(0.0)


def play_chime(kind="wake"):
    """A soft two-note 'ding' so you know Turtle is listening (or going to sleep)."""
    sr = 22050
    notes = [660, 990] if kind == "wake" else [880, 587]
    pieces = []
    for freq in notes:
        t = np.arange(int(sr * 0.09)) / sr
        envelope = np.minimum(1, t * 80) * np.exp(-t * 18)
        pieces.append(np.sin(2 * np.pi * freq * t) * envelope * 0.25)
    sd.play(np.concatenate(pieces).astype(np.float32), sr)
    sd.wait()


if __name__ == "__main__":
    sentence = " ".join(sys.argv[1:]) or "Hello! I'm Turtle, your personal assistant. How can I help?"
    voice = Voice()
    play_chime()
    voice.speak(sentence, on_level=lambda level: print("#" * int(level * 40)))
