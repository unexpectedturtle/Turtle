"""
voice.py - Turtle's voice: Kokoro (the natural ones, natural_voice.py) or Piper. Both free and offline.

To start talking fast, one thread turns text into audio sentence by sentence while
another thread plays it. While playing, we measure how loud each slice of audio is
and report it, so the orb can "move with the voice".

Test it on its own:   python voice.py "Hello, I am Turtle."
"""

import logging
import queue
import re
import sys
import threading

import numpy as np
import sounddevice as sd

import config

log = logging.getLogger("turtle")
BLOCK = 1024  # samples played at a time (~46 ms): small enough for a smooth orb


# Written things that sound odd when read out, and how to say them.
SPOKEN = [(r"\b(\d{1,2}):00 ?([AaPp])\.?[Mm](?![a-zA-Z])", r"\1 \2M"), (r"\u00b0 ?[CF]\b|\u00b0", " degrees"),
          (r" & ", " and "), (r"\be\.g\.", "for example"), (r"\bi\.e\.", "that is"), (r"\betc\.", "and so on."),
          (r"\bvs\.?(?= )", "versus"), (r"(?<=\d) ?GB\b", " gigabytes"), (r"(?<=\d) ?MB\b", " megabytes"),
          (r"(?<=\d) ?km/h\b", " kilometres an hour"), (r"(?<=\d) ?GHz\b", " gigahertz"),
          (r"(?<![\d-])(\d{1,4})-(\d{1,4})(?![\d-])", r"\1 to \2")]      # "3-5", but not a date


def soften(audio, rate):
    """A 6 ms fade at both ends of a sentence, so it never starts or ends with a click."""
    length = min(int(rate * 0.006), len(audio) // 2)
    if not length:
        return audio
    faded = audio.astype(np.float32)
    ramp = np.linspace(0.0, 1.0, length, dtype=np.float32)
    faded[:length] *= ramp
    faded[-length:] *= ramp[::-1]
    return faded.astype(np.int16)


def clean_for_speech(text: str) -> str:
    """Remove things that sound silly when read aloud (markdown, links, emojis)."""
    text = re.sub(r"https?://\S+", "", text)
    for written, spoken in SPOKEN:
        text = re.sub(written, spoken, text)
    text = re.sub(r"[*_`#>|~\[\]]", "", text)
    text = re.sub(r"[^\x00-ɏ‘-”.,!?;:'\"()%&$-]", "", text)  # emojis & symbols
    return re.sub(r"\s+", " ", text).strip().lstrip(" .,;:!?-")


def installed_voices() -> list:
    """Every voice Turtle can use, the most natural ones first."""
    import natural_voice
    return natural_voice.installed() + sorted(p.stem for p in config.PIPER_DIR.glob("*.onnx"))


class Voice:
    def __init__(self, voice_name=None, rate=None):
        self._stop = threading.Event()
        self.speaking = False
        self.load(voice_name or config.PIPER_VOICE, rate or config.SPEAKING_RATE)

    def load(self, voice_name, rate):
        """Load a voice (also used to switch voice from the Settings window without restarting)."""
        if voice_name.endswith("-kokoro"):
            from types import SimpleNamespace
            try:
                from natural_voice import NaturalVoice
                natural = NaturalVoice(voice_name)
                self.sample_rate, self.settings = natural.config.sample_rate, SimpleNamespace(length_scale=rate)
                self.piper = natural
                return
            except Exception as error:      # never be silent: an ordinary voice is better than none
                log.warning("The voice %s doesn't work (%s). Using %s.", voice_name, error, config.BACKUP_VOICE)
                voice_name = config.BACKUP_VOICE
        from piper_tts import PiperVoice, SynthesisConfig

        path = config.PIPER_DIR / f"{voice_name}.onnx"
        if not path.exists():
            raise FileNotFoundError(f"Piper voice not found: {path}. Run:  python setup_models.py")
        piper = PiperVoice.load(str(path))
        self.sample_rate = piper.config.sample_rate
        # Expression: 0.5 is the voice as it was trained; higher is livelier, lower is flatter.
        lively = 0.4 + 1.2 * config.VOICE_EXPRESSION
        extra = {}
        if abs(config.VOICE_EXPRESSION - 0.5) > 0.01:
            extra = {"noise_scale": piper.config.noise_scale * lively,
                     "noise_w_scale": piper.config.noise_w_scale * lively}
        self.settings = SynthesisConfig(length_scale=rate, **extra)
        self.piper = piper

    closed = False                  # True once the program is ending: nothing new may be said

    @property
    def stopped(self) -> bool:
        """Was the last thing it said cut short?"""
        return self._stop.is_set()

    def stop(self):
        """Interrupt Turtle mid-sentence."""
        self._stop.set()

    def close(self):
        """Stop for good."""
        self.closed = True
        self._stop.set()

    def render(self, text):
        """The sound of `text` without playing it: (16-bit samples, sample rate). For voice messages."""
        text = clean_for_speech(text)
        if not text:
            raise ValueError("nothing to say")
        pieces = [chunk.audio_int16_array for chunk in self.piper.synthesize(text, self.settings)]
        gap = np.zeros(int(self.sample_rate * 0.12), np.int16)
        return np.concatenate([np.concatenate([soften(p, self.sample_rate), gap]) for p in pieces]), self.sample_rate

    def ring(self, on_level=None, seconds=600):
        """Ring like an alarm clock until stop() is called (hotkey, "Hey Turtle") or `seconds` have passed."""
        self._stop.clear()
        if self.closed:
            return
        self.speaking = True
        rate, tone = 22050, alarm_tone(22050)
        try:
            with sd.OutputStream(samplerate=rate, channels=1, dtype="int16") as stream:
                played = 0
                while played < seconds * rate and not self._stop.is_set():
                    for start in range(0, len(tone), BLOCK):
                        if self._stop.is_set():
                            break
                        block = tone[start:start + BLOCK]
                        if on_level:
                            on_level(float(min(1.0, np.abs(block).max() / 32767)))
                        stream.write(block)
                    played += len(tone)
        finally:
            self.speaking = False
            if on_level:
                on_level(0.0)

    def speak(self, text, on_level=None):
        """Say `text` out loud. Blocks until finished (or stopped)."""
        text = clean_for_speech(text)
        if not text:
            return
        self._stop.clear()
        if self.closed:
            return
        self.speaking = True
        audio_queue = queue.Queue(maxsize=8)
        piper, settings, rate = self.piper, self.settings, self.sample_rate   # the voice may change meanwhile
        finished = threading.Event()

        def hand_over(item):
            while not finished.is_set():       # never wait for a speaker that was already stopped
                try:
                    return audio_queue.put(item, timeout=0.2)
                except queue.Full:
                    pass

        def synthesize():
            try:
                for chunk in piper.synthesize(text, settings):  # one chunk per sentence
                    if self._stop.is_set() or finished.is_set():
                        break
                    hand_over(chunk.audio_int16_array)
            finally:
                hand_over(None)  # "no more audio"

        threading.Thread(target=synthesize, daemon=True).start()
        try:
            with sd.OutputStream(samplerate=rate, channels=1, dtype="int16") as stream:
                while (audio := audio_queue.get()) is not None:
                    gap = np.zeros(int(rate * 0.12), np.int16)  # breath between sentences
                    audio = np.concatenate([soften(audio, rate), gap])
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
            finished.set()
            self.speaking = False
            if on_level:
                on_level(0.0)


def alarm_tone(rate: int = 22050):
    """One "beep-beep-beep-beep" followed by a quiet two seconds (that gap is when it can hear you)."""
    t = np.arange(int(rate * 0.18)) / rate
    beep = (np.sign(np.sin(2 * np.pi * 880 * t)) * 0.35 + np.sin(2 * np.pi * 1760 * t) * 0.55) * np.minimum(1, t * 200)
    pause = np.zeros(int(rate * 0.09))
    one = np.concatenate([beep, pause])
    return (np.concatenate([one, one, one, one, np.zeros(int(rate * 2.2))]) * 0.9 * 32767).astype(np.int16)


def play_chime(kind="wake"):
    """A soft two-note 'ding' so you know Turtle is listening (or going to sleep)."""
    sr = 22050
    notes = [660, 990] if kind == "wake" else [880, 587]
    pieces = []
    for freq in notes:
        t = np.arange(int(sr * 0.09)) / sr
        envelope = np.minimum(1, t * 80) * np.exp(-t * 18)
        pieces.append(np.sin(2 * np.pi * freq * t) * envelope * 0.25)
    try:
        sd.play(np.concatenate(pieces).astype(np.float32), sr)
        sd.wait()
    except Exception as error:         # headphones just disconnected: a beep isn't worth stopping for
        log.warning("The beep couldn't play: %s", error)


if __name__ == "__main__":
    sentence = " ".join(sys.argv[1:]) or "Hello! I'm Turtle, your personal assistant. How can I help?"
    voice = Voice()
    play_chime()
    voice.speak(sentence, on_level=lambda level: print("#" * int(level * 40)))
