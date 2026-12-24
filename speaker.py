"""
speaker.py - recognises YOUR voice, so Turtle ignores other people (friends on Discord,
videos, people in the room) even when they say "Hey Turtle".

How it works:
  1. "Teach Turtle my voice" records you saying "Hey Turtle" a few times.
  2. A small free voice-ID model (WeSpeaker ResNet34, runs offline) turns each recording
     into a "voiceprint": 256 numbers that describe how your voice sounds.
  3. Every time someone says "Hey Turtle", Turtle makes a voiceprint of that too and
     compares it with yours. Too different = not you = ignored.

It isn't perfect (a recording of you, or a very similar voice, can still get through),
but it stops other people from using Turtle.

Try it:   python speaker.py            (prints how similar your recordings are to each other)
"""

import logging
import os
import time
import wave
import zipfile
from pathlib import Path

import numpy as np

import config

SIZE = 256                # numbers in a voiceprint

MODEL = config.MODELS_DIR / "speaker" / "voxceleb_resnet34_LM.onnx"
VOICEPRINT = config.DATA_DIR / "voiceprint.npy"
log = logging.getLogger("turtle")
SAMPLES = config.DATA_DIR / "wake_samples" / "positive"
ENOUGH = 4                       # recordings; with fewer, teaching has failed


def taught() -> bool:
    """Did you ever teach Turtle your voice? (there is a voiceprint, or enough recordings for one)"""
    return VOICEPRINT.exists() or len(list(SAMPLES.glob("*.wav"))) >= ENOUGH


# ------------------------------------------------------------------ sound -> numbers (Kaldi "fbank")
def _mel_banks(num_bins=80, fft=512, rate=16000, low=20.0):
    def mel(f):
        return 1127.0 * np.log(1.0 + f / 700.0)
    high = rate / 2
    mel_low, mel_high = mel(low), mel(high)
    centers = np.linspace(mel_low, mel_high, num_bins + 2)
    freqs = np.arange(fft // 2) * rate / fft          # Kaldi leaves out the top (Nyquist) bin
    mels = mel(freqs)
    banks = np.zeros((num_bins, fft // 2), dtype=np.float32)
    for i in range(num_bins):
        left, center, right = centers[i], centers[i + 1], centers[i + 2]
        up = (mels - left) / (center - left)
        down = (right - mels) / (right - center)
        banks[i] = np.maximum(0.0, np.minimum(up, down))
    return banks


_BANKS = _mel_banks()
_WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(400) / 399)) ** 0.85   # Kaldi's "povey" window


def fbank(audio_int16: np.ndarray) -> np.ndarray:
    """80 log-mel energies every 10 ms - the input the voice-ID model expects."""
    x = audio_int16.astype(np.float32)                 # Kaldi works on the raw int16 scale
    if len(x) < 400:
        x = np.pad(x, (0, 400 - len(x)))
    count = 1 + (len(x) - 400) // 160
    frames = np.lib.stride_tricks.sliding_window_view(x, 400)[::160][:count].copy()
    frames -= frames.mean(axis=1, keepdims=True)                         # remove DC offset
    frames[:, 1:] -= 0.97 * frames[:, :-1].copy()                        # pre-emphasis
    frames[:, 0] -= 0.97 * frames[:, 0]
    frames *= _WINDOW
    power = np.abs(np.fft.rfft(frames, n=512)) ** 2
    feats = np.log(np.maximum(power[:, :256] @ _BANKS.T, np.finfo(np.float32).eps))
    return (feats - feats.mean(axis=0)).astype(np.float32)               # mean normalisation


# ------------------------------------------------------------------ the voice-ID model
class VoiceID:
    def __init__(self):
        import onnxruntime as ort
        if not MODEL.exists():
            raise FileNotFoundError(f"Voice-ID model missing: {MODEL} (run setup_models.py)")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])
        self._voiceprint, self.look_again = None, 0.0
        self.load_voiceprint()

    @property
    def voiceprint(self):
        """What your voice looks like, or None. A file that was in use at the start is read again here, whoever asks."""
        if self.look_again and time.time() >= self.look_again:
            self.load_voiceprint(tries=1)
        return self._voiceprint

    @voiceprint.setter
    def voiceprint(self, value):
        self._voiceprint = value

    def load_voiceprint(self, tries=8):
        self.look_again = 0.0
        if not VOICEPRINT.exists():
            if self._voiceprint is None and taught():                       # the file is gone, your recordings are not
                log.warning("The voiceprint was missing. Made again from %d of your recordings.", self.enroll_from_folder())
            return
        try:
            for attempt in range(tries):
                try:
                    saved = np.load(VOICEPRINT)
                    break
                except OSError:                                         # held by a backup or a virus scan: wait a moment
                    if attempt == tries - 1:
                        raise
                    time.sleep(0.1)
            if saved.shape != (SIZE,) or not np.isfinite(saved).all() or not 0.9 < np.linalg.norm(saved) < 1.1:
                raise ValueError("not a voiceprint")
            self.voiceprint = saved
        except (OSError, ValueError, EOFError, TypeError, AttributeError, zipfile.BadZipFile) as error:     # a power cut while saving: without it, everybody could use Turtle
            held = isinstance(error, PermissionError)                   # only in use, not damaged: leave the file alone, read it later
            self.look_again = time.time() + 10 if held else 0.0
            if held and self._voiceprint is not None:
                return                                                  # still in use, and the recordings already gave one
            made = self.enroll_from_folder(save=not held)
            log.warning("The voiceprint could not be read (%s). Made again from %d of your recordings.", type(error).__name__, made)

    def embed(self, audio_int16) -> np.ndarray:
        feats = fbank(np.asarray(audio_int16))[None]
        vector = self.session.run(None, {"feats": feats})[0][0]
        return vector / (np.linalg.norm(vector) + 1e-9)

    def similarity(self, audio_int16) -> float:
        """-1..1: how much this sounds like you. Returns 1.0 if no voiceprint is saved yet."""
        if self.voiceprint is None:
            return 1.0
        return float(np.dot(self.embed(audio_int16), self.voiceprint))

    def is_owner(self, audio_int16) -> bool:
        return self.similarity(audio_int16) >= config.VOICE_MATCH

    def enroll(self, clips, save=True) -> int:
        """Make your voiceprint from recordings of you. Returns how many were used."""
        vectors = [self.embed(clip) for clip in clips if len(clip) >= 16000 * 0.5]
        if not vectors:
            return 0
        mean = np.mean(vectors, axis=0)
        self.voiceprint = mean / np.linalg.norm(mean)
        if save:
            try:
                VOICEPRINT.parent.mkdir(parents=True, exist_ok=True)
                spare = VOICEPRINT.with_suffix(".new")                  # in one step: a crash can't leave half a voiceprint
                with open(spare, "wb") as file:
                    np.save(file, self.voiceprint)
                os.replace(spare, VOICEPRINT)
            except OSError as error:                                    # in use, or the disk is full: it still works until Turtle stops
                log.warning("The voiceprint could not be saved: %s", error)
        return len(vectors)

    def enroll_from_folder(self, folder: Path = SAMPLES, save=True) -> int:
        clips = []
        for path in sorted(Path(folder).glob("*.wav")):
            try:
                clips.append(read_wav(path))
            except (OSError, EOFError, ValueError, wave.Error) as error:       # ValueError: cut off in the middle of a number
                log.warning("Skipped the recording %s: %s", path.name, error)
        return self.enroll(clips, save)


def read_wav(path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


if __name__ == "__main__":
    voice = VoiceID()
    clips = [read_wav(p) for p in sorted(SAMPLES.glob("*.wav"))]
    if not clips:
        print("No recordings yet. Use 'Teach Turtle my voice' in the tray menu first.")
    else:
        print("Voiceprint made from", voice.enroll(clips), "recordings.")
        for clip in clips[:5]:
            print(f"  similarity {voice.similarity(clip):.2f}")
