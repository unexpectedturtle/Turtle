"""
voice_note.py - turn Turtle's speech into a small voice message (Ogg/Opus) that Telegram plays as a voice note.
PyAV (already installed for the speech recogniser) does the encoding: nothing new, nothing online.
"""

import io

import av
import numpy as np

RATE = 48000                      # Opus takes 8, 12, 16, 24 or 48 kHz


def to_ogg(samples, rate: int) -> bytes:
    """Mono 16-bit samples -> the bytes of an Ogg/Opus file."""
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
