"""
natural_voice.py - Turtle's most natural voices, using Kokoro (free, offline, no key).

voice.py uses a voice from here when its name ends in "-kokoro", and a Piper voice otherwise. Both
kinds work the same way: synthesize(text, settings) gives the sound one sentence at a time.
"""

import logging
import re
import threading
from types import SimpleNamespace

import numpy as np

import config

MODEL = config.MODELS_DIR / "kokoro" / "kokoro-v1.0.onnx"
STYLES = config.MODELS_DIR / "kokoro" / "voices-v1.0.bin"
THREADS = 8             # plenty for speech, and the rest of the laptop stays free
FIRST_PIECE = 90        # letters: a long first sentence is cut at a comma, so Turtle starts talking sooner
LONGEST_START = 160     # letters: without a comma it is cut before "and" or "because", and else at a space
JOINS = "and|but|or|because|which|that|so|while|when|if|with|for|to"

# Our name for it: ({Kokoro's voice: how much of it}, accent)
VOICES = {
    "en_GB-butler-kokoro": ({"bm_george": 0.6, "bm_lewis": 0.4}, "en-gb"),      # like Jarvis
    "en_GB-george-kokoro": ({"bm_george": 1.0}, "en-gb"),
    "en_GB-fable-kokoro": ({"bm_fable": 1.0}, "en-gb"),
    "en_GB-emma-kokoro": ({"bf_emma": 1.0}, "en-gb"),
    "en_US-michael-kokoro": ({"am_michael": 1.0}, "en-us"),
    "en_US-fenrir-kokoro": ({"am_fenrir": 1.0}, "en-us"),
    "en_US-heart-kokoro": ({"af_heart": 1.0}, "en-us"),
    "en_US-bella-kokoro": ({"af_bella": 1.0}, "en-us"),
}

_engine = None
_lock = threading.Lock()


def installed() -> list:
    return list(VOICES) if MODEL.exists() and STYLES.exists() else []


def _load_engine():
    """The big model, loaded once and shared by all these voices."""
    global _engine
    with _lock:
        if _engine is None:
            import onnxruntime
            from kokoro_onnx import Kokoro

            logging.getLogger("phonemizer").setLevel(logging.ERROR)
            options = onnxruntime.SessionOptions()
            options.intra_op_num_threads = THREADS
            session = onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])
            _engine = Kokoro.from_session(session, str(STYLES))
        return _engine


def sentences(text) -> list:
    pieces = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if re.search(r"\w", s)]
    if pieces and len(pieces[0]) > FIRST_PIECE:
        first = pieces[0]
        cut = re.search(rf"^.{{25,{LONGEST_START}}}?[,;:](?=\s)", first)
        if not cut and len(first) > LONGEST_START:
            cut = re.search(rf"^.{{60,{LONGEST_START}}}?(?=\s(?:{JOINS})\s)", first) or re.search(rf"^.{{100,{LONGEST_START}}}?(?=\s)", first)
        if cut:
            pieces[:1] = [cut.group(), pieces[0][cut.end():].strip()]
    return [s for s in pieces if s]


class NaturalVoice:
    def __init__(self, name):
        if name not in VOICES or not installed():
            raise FileNotFoundError(f"Voice not found: {name}. Run:  python setup_models.py")
        mix, self.accent = VOICES[name]
        self.engine = _load_engine()
        self.style = sum(self.engine.get_voice_style(part) * much for part, much in mix.items())
        self.config = SimpleNamespace(sample_rate=24000)
        self._say("Hello.", 1.0)                    # the first one is slow: get it over with now

    def _say(self, text, speed):
        with _lock:
            sound, _rate = self.engine.create(text, voice=self.style, speed=speed, lang=self.accent)
        return (np.clip(sound * 1.25, -0.98, 0.98) * 32767).astype(np.int16)

    def synthesize(self, text, settings):
        speed = min(2.0, max(0.5, 1 / settings.length_scale))
        for sentence in sentences(text):
            try:
                yield SimpleNamespace(audio_int16_array=self._say(sentence, speed))
            except ValueError as error:             # nothing in it that can be said
                logging.getLogger("turtle").warning("Skipped a sentence: %s", error)
