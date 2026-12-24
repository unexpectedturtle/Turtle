"""
audio.py - the microphone.

The microphone is opened ONCE and stays open. A background callback drops each
80 ms chunk of sound ("frame") into a queue, and whoever needs audio (the wake word
detector, then the listener) takes frames out of the queue in order.
"""

import queue
import time

import numpy as np
import sounddevice as sd

import config

stuck = []        # threads that did not come back from the sound library (see voice.py): closing it under them could end Turtle


def inside(*threads):
    """These may still be waiting inside the sound library."""
    stuck[:] = [thread for thread in [*stuck, *threads] if thread.is_alive()]


class Microphone:
    def __init__(self, device=None):
        self.device = config.MIC_DEVICE if device is None else device
        self.name = config.MIC_NAME if device is None else ""
        self.frames = queue.Queue(maxsize=500)  # ~40 s of audio before old frames are dropped
        self.stream = None
        self.last_sound = 0.0                 # when the microphone last gave anything (for the self-check)

    def _open(self, device):
        self.stream = sd.InputStream(
            samplerate=config.SAMPLE_RATE,
            blocksize=config.FRAME_SAMPLES,
            channels=1,
            dtype="int16",
            device=device,
            callback=self._on_audio,
        )
        self.stream.start()

    def _on_audio(self, indata, frame_count, time_info, status):
        """Called by sounddevice on its own thread every 80 ms with fresh audio."""
        if indata.any():
            self.last_sound = time.time()
        try:
            self.frames.put_nowait(indata[:, 0].copy())
        except queue.Full:
            self.frames.get_nowait()  # drop the oldest frame to make room
            self.frames.put_nowait(indata[:, 0].copy())

    def _number(self):
        """The microphone you picked. Found by its name: the numbers change when something is plugged in."""
        if not self.name:
            return self.device
        return next((number for number, d in enumerate(sd.query_devices())
                     if d["name"] == self.name and d["max_input_channels"] > 0 and d["hostapi"] == sd.default.hostapi), None)

    def start(self):
        device = self._number()
        try:
            self._open(device)
        except Exception:
            if device is None:
                raise
            self._open(None)        # the one you picked is gone: use Windows' default

    def stop(self):
        stream, self.stream = self.stream, None
        if stream:
            stream.stop()
            stream.close()

    def restart(self):
        """Open the microphone again after it was unplugged or the laptop slept."""
        try:
            self.stop()
        except Exception:
            pass                    # it's already gone
        if not any(thread.is_alive() for thread in stuck):
            try:
                sd._terminate()     # makes the sound library look for new devices
            except Exception:
                pass                # the last try ended half-way: it is closed already, and only opening it helps
            sd._initialize()
        self.start()

    def read(self, timeout=1.0):
        """Next 80 ms frame (1280 int16 samples), or None if nothing arrived in time."""
        try:
            return self.frames.get(timeout=timeout)
        except queue.Empty:
            return None

    def clear(self):
        """Throw away buffered audio (e.g. Turtle's own voice while it was speaking)."""
        while not self.frames.empty():
            try:
                self.frames.get_nowait()
            except queue.Empty:
                break


def strength(frame) -> float:
    """How strong a frame is (not capped like the orb's loudness, so a loud voice still stands out)."""
    return float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))


def loudness(frame) -> float:
    """How loud a frame is, from 0.0 (silent) to about 1.0 (very loud). Used by the orb."""
    return min(1.0, strength(frame) / 32768 * 12)
