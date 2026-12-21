"""
voice_note.py - turn Turtle's speech into a small voice message (Ogg/Opus) that Telegram plays as a voice note.
PyAV (already installed for the speech recogniser) does the encoding: nothing new, nothing online.
"""

import io
import sys
import wave

import numpy as np

RATE = 48000                      # Opus takes 8, 12, 16, 24 or 48 kHz


def _real_av():
    """compat.py puts an empty placeholder where PyAV should be (Smart App Control may block it). Voice messages need the real one."""
    stub = sys.modules.get("av")
    if stub is not None and not getattr(stub, "__turtle_stub__", False):
        return stub
    sys.modules.pop("av", None)
    try:
        import av
        return av
    except Exception:
        if stub is not None:
            sys.modules["av"] = stub
        raise


def to_wav(samples, rate: int) -> bytes:
    """The plain fallback: a .wav file, which needs nothing extra."""
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(np.asarray(samples, dtype=np.int16).tobytes())
    return out.getvalue()


def to_ogg(samples, rate: int) -> bytes:
    """Mono 16-bit samples -> the bytes of an Ogg/Opus file."""
    av = _real_av()
    samples = np.asarray(samples, dtype=np.int16).reshape(1, -1)
    if samples.size == 0:
        raise ValueError("no sound to send")
    out = io.BytesIO()
    with av.open(out, "w", format="ogg") as container:
        stream = container.add_stream("libopus", rate=RATE)
        stream.layout = "mono"
        resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="mono")
        frame.sample_rate = rate
        for piece in resampler.resample(frame) + resampler.resample(None):
            for packet in stream.encode(piece):
                container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return out.getvalue()
