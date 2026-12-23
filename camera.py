"""
camera.py - one photo with the laptop's own camera, for your own phone: "take a photo with my camera and send it to me",
and for the guard (see guard.py). The photo is only kept in memory and is never shown to an AI.

PyAV (already installed for the speech recogniser) reads the camera: nothing new, nothing online. The camera's light goes on.
"""

import logging
import threading
import time

log = logging.getLogger("turtle.camera")

WARM_UP = 1.0                    # seconds: the first pictures of a camera are dark
_one_at_a_time = threading.Lock()


def _av():
    import voice_note
    return voice_note._real_av()                 # compat.py may have put an empty placeholder where PyAV should be


def names() -> list:
    """The cameras of this laptop, as Windows calls them."""
    from av.device import enumerate_input_devices
    return [device.name for device in enumerate_input_devices("dshow") if "video" in device.media_types]


def _open(name: str):
    return _av().open(f"video={name}", format="dshow")


def _take(seconds: float) -> bytes:
    _av()
    problem = None
    for name in names():                         # a second one, when the first is in use or only pretends to be a camera
        try:
            with _open(name) as source:
                begun, last = time.monotonic(), None
                for frame in source.decode(video=0):
                    last = frame
                    if time.monotonic() - begun >= min(WARM_UP, seconds / 2):
                        break
                if last is not None:
                    return as_jpeg(last)
        except Exception as error:               # in use by another program, or switched off in Windows' privacy settings
            problem = error
    if problem:
        log.warning("The camera gave no picture (%s)", type(problem).__name__)
    return b""


def as_jpeg(frame) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    pixels = frame.to_ndarray(format="rgb24")
    height, width = pixels.shape[:2]
    image = QImage(pixels.tobytes(), width, height, width * 3, QImage.Format.Format_RGB888)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    return bytes(out.data()) if image.save(out, "JPG", 88) else b""


def photo(seconds=8) -> bytes:
    """A .jpg picture, or b"" when there is no camera, it is in use, or it takes longer than `seconds`: nobody waits for a stuck camera."""
    found = []

    def work():
        with _one_at_a_time:
            if time.monotonic() < latest:        # asked for long ago, while the camera was stuck: not any more
                try:
                    found.append(_take(seconds))
                except Exception:
                    log.exception("Taking a photo failed")
    latest = time.monotonic() + seconds
    worker = threading.Thread(target=work, daemon=True, name="camera")
    worker.start()
    worker.join(seconds)
    return found[0] if found else b""
