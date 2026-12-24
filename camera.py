"""
camera.py - the laptop's own camera and microphone, for your own phone: "take a photo with my camera and send it to me",
/video and /sound (see telegram_bot.py), and a photo for the guard (see guard.py). What is taken is only kept in memory
and is never shown to an AI.

PyAV (already installed for the speech recogniser) reads the camera and packs the video: nothing new, nothing online.
The camera's light goes on.

A camera can stop answering in the middle of a picture, and a program can't stop a thread that waits for it. So the
camera and the microphone are read by a second process: this same file, started on its own. It writes one line of JSON
and then what it took, and ends. When it takes too long, Turtle ends it, and the camera is free for the next time.
"""

import ctypes
import io
import json
import logging
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from fractions import Fraction

log = logging.getLogger("turtle.camera")

WARM_UP = 1.0                    # seconds: the first pictures of a camera are dark
RATE = 16000                     # samples of sound in a second, as audio.py records them
WIDEST = 1280                    # pixels: a wider video is made smaller
MILLISECOND = Fraction(1, 1000)  # the clock of the pictures in a video
WHY = ("none", "in use", "no microphone", "refused", "no pyav", "broken")          # all that the other process may say went wrong
_lock = threading.Lock()         # only for looking at _using and changing it, never held while a picture is taken
_using = None                    # the process that has the camera right now


class CameraProblem(Exception):
    """One of the words in WHY."""


# ------------------------------------------------------------------ in the camera process
def _blocked():
    if os.environ.get("TURTLE_NO_CAMERA"):       # the tests: nothing is ever opened
        raise CameraProblem("refused")


def _av():
    import voice_note
    return voice_note._real_av()                 # compat.py may have put an empty placeholder where PyAV should be


def names() -> list:
    """The cameras of this laptop, as Windows calls them."""
    _blocked()
    from av.device import enumerate_input_devices
    return [device.name for device in enumerate_input_devices("dshow") if "video" in device.media_types]


def _open(name: str):
    _blocked()
    return _av().open(f"video={name}", format="dshow")


def _take(seconds: float) -> bytes:
    _av()
    found, problem = names(), None
    for name in found:                           # a second one, when the first is in use or only pretends to be a camera
        last = None
        try:
            with _open(name) as source:
                begun = time.monotonic()
                for frame in source.decode(video=0):
                    last = frame
                    if time.monotonic() - begun >= min(WARM_UP, seconds / 2):
                        break
        except CameraProblem:
            raise
        except Exception as error:               # in use by another program, or switched off in Windows' privacy settings
            problem = error
        if last is not None:
            return as_jpeg(last)                 # the camera is closed by now: its light is not on while the picture is made
    raise CameraProblem("in use" if found or problem else "none")


def _microphone():
    _blocked()
    try:
        import audio
        microphone = audio.Microphone()          # the one picked in Settings, else Windows' default
        microphone.start()
    except Exception as error:
        raise CameraProblem("no microphone") from error
    return microphone


def _let_go(microphone):
    try:
        if microphone:
            microphone.stop()
    except Exception:
        pass                                     # the process ends right after this anyway


def _hear(microphone, wanted: int, pieces: list):
    """The sound so far in `pieces`, filled up to `wanted` samples, or less when the microphone stops giving."""
    import numpy as np
    got = sum(len(piece) for piece in pieces)
    while microphone and got < wanted:
        piece = microphone.read(2.0)
        if piece is None:
            break
        pieces.append(piece)
        got += len(piece)
    return np.concatenate(pieces)[:wanted] if pieces else np.zeros(0, np.int16)


def _sound_packets(film, samples) -> list:
    import voice_note
    av = _av()
    stream = film.add_stream("aac", rate=voice_note.RATE)
    stream.codec_context.layout = "mono"
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=voice_note.RATE)
    frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
    frame.sample_rate, frame.pts, frame.time_base = RATE, 0, Fraction(1, RATE)       # without a time of its own the sound gets none
    packets = []
    for piece in resampler.resample(frame) + resampler.resample(None):
        packets += stream.encode(piece)
    return packets + stream.encode(None)


def _record(source, microphone, seconds: float):
    """(.mp4, has sound) from an open camera, or None when it gives no picture."""
    pictures = source.decode(video=0)
    try:
        begun = time.monotonic()
        for frame in pictures:
            if time.monotonic() - begun >= WARM_UP:
                break
        else:
            return None
    except Exception:
        return None
    if microphone:
        microphone.clear()                       # from this moment both count from nothing
    begun = time.perf_counter()
    out, packets, heard = io.BytesIO(), [], []
    with _av().open(out, "w", format="mp4") as film:
        stream, last, whole = None, -1, False
        while True:
            try:
                frame = next(pictures)
            except Exception:                    # pulled out, or StopIteration: keep what there is
                break
            at = time.perf_counter() - begun     # a camera's pace is not steady: each picture gets the time it came
            if at >= seconds:
                whole = True
                break
            if stream is None:
                width = min(frame.width, WIDEST)
                height = frame.height * width // frame.width
                stream = film.add_stream("libx264", rate=30, options={"preset": "veryfast"})
                size = stream.codec_context
                size.width, size.height = width - width % 2, height - height % 2              # H.264 wants even sizes
                size.pix_fmt, size.bit_rate = "yuv420p", 1_500_000                            # about 11 MB for a minute
                size.time_base = MILLISECOND
            picture = frame.reformat(size.width, size.height, "yuv420p")
            last = max(last + 1, int(at * 1000))
            picture.pts, picture.time_base, picture.pict_type = last, MILLISECOND, 0
            packets += stream.encode(picture)    # at once: a minute of raw pictures is gigabytes
            while microphone and not microphone.frames.empty():
                piece = microphone.read(0.1)
                if piece is not None:
                    heard.append(piece)
        if stream is None:
            return None
        packets += stream.encode(None)
        samples = _hear(microphone, int((seconds if whole else last / 1000) * RATE), heard)
        if len(samples):
            packets += _sound_packets(film, samples)
        for packet in sorted(packets, key=lambda packet: packet.dts * packet.time_base):      # picture and sound in turns
            film.mux(packet)
    return out.getvalue(), bool(len(samples))


def _film(seconds: float) -> tuple:
    """(.mp4, has sound). Without a microphone the video is silent."""
    _av()
    try:
        microphone = _microphone()
    except CameraProblem as problem:
        if str(problem) != "no microphone":
            raise
        microphone = None
    try:
        found = names()
        for name in found:
            try:
                source = _open(name)
            except CameraProblem:
                raise
            except Exception:
                continue
            with source:
                video = _record(source, microphone, seconds)
            if video:
                return video
        raise CameraProblem("in use" if found else "none")
    finally:
        _let_go(microphone)


def _listen(seconds: float) -> bytes:
    """Only the sound, as a voice message (.ogg)."""
    import voice_note
    _av()
    microphone = _microphone()
    try:
        microphone.clear()
        samples = _hear(microphone, int(seconds * RATE), [])
    finally:
        _let_go(microphone)
    if not len(samples):
        raise CameraProblem("no microphone")
    return voice_note.to_ogg(samples, RATE)


def as_jpeg(frame) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    pixels = frame.to_ndarray(format="rgb24")
    height, width = pixels.shape[:2]
    image = QImage(pixels.tobytes(), width, height, width * 3, QImage.Format.Format_RGB888)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    return bytes(out.data()) if image.save(out, "JPG", 88) else b""


def _answer(content: bytes = b"", sound=False, why=""):
    """The one answer, and then this process is over at once: nothing that closes slowly can hold it up."""
    header = {"ok": False, "why": why} if why else {"ok": True, "size": len(content), "sound": sound}
    left = memoryview(json.dumps(header).encode() + b"\n" + content)
    while left:
        left = left[os.write(1, left):]
    os._exit(0)


def _die_with_parent(most: float):
    """This process never outlives Turtle, and never its own time."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype, kernel.OpenProcess.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.WaitForSingleObject.restype, kernel.WaitForSingleObject.argtypes = wintypes.DWORD, [wintypes.HANDLE, wintypes.DWORD]
    parent = kernel.OpenProcess(0x00100000, False, os.getppid())        # SYNCHRONIZE: only to be told when it ends

    def wait():
        if parent:
            kernel.WaitForSingleObject(parent, int(most * 1000))
        else:
            time.sleep(most)
        os._exit(1)
    threading.Thread(target=wait, daemon=True).start()


def _child(arguments: list):
    job, seconds, most = arguments[0], float(arguments[1]), float(arguments[2])
    _die_with_parent(most)
    try:
        if job == "photo":
            _answer(_take(seconds))
        elif job == "video":
            _answer(*_film(seconds))
        else:
            _answer(_listen(seconds), True)
    except CameraProblem as problem:
        _answer(why=str(problem))
    except ImportError:                          # PyAV is missing, or Windows' Smart App Control blocks it
        _answer(why="no pyav")
    except Exception:
        _answer(why="broken")


# ------------------------------------------------------------------ in Turtle
def _python() -> tuple:
    """(the Python to start, its environment). The python.exe of a virtual environment only starts the real one, so
    ending it would not end the one that holds the camera. This is how Python's own multiprocessing does it."""
    env, real = dict(os.environ), getattr(sys, "_base_executable", sys.executable)
    if os.path.normcase(real) != os.path.normcase(sys.executable):
        env["__PYVENV_LAUNCHER__"] = sys.executable
        return real, env
    return sys.executable, env


def _start(job: str, seconds: float, most: float):
    python, env = _python()
    return subprocess.Popen([python, os.path.abspath(__file__), job, str(seconds), str(most)], env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def _end(process, wait=0.5):
    """Windows ends a process in its own time, and a stuck driver may take long: never wait for it without a limit."""
    try:
        process.kill()
        process.wait(timeout=wait)
    except (OSError, subprocess.TimeoutExpired):
        log.warning("The camera process has not ended yet")


def busy() -> bool:
    """Is a photo or a video being taken? Recording only sound leaves the camera free."""
    process = _using
    return process is not None and process.poll() is None


def _understand(answer: bytes) -> tuple:
    """(content, has sound, why) from what the camera process wrote."""
    import phone_files
    head, _, content = answer.partition(b"\n")
    try:
        header = json.loads(head)
    except (ValueError, RecursionError):
        return b"", False, "broken"
    if not isinstance(header, dict):
        return b"", False, "broken"
    if header.get("ok") is True and header.get("size") == len(content) and 0 < len(content) <= phone_files.LIMIT:
        return content, header.get("sound") is True, ""
    why = header.get("why")
    return b"", False, why if header.get("ok") is False and why in WHY else "broken"


def _ask(job: str, seconds: float, most: float, goes_on=lambda: True) -> tuple:
    """(content, has sound, why not). A photo takes the camera from a video; a video never takes it from anyone."""
    global _using
    deadline = time.monotonic() + most
    with _lock:
        if job != "sound" and busy():
            if job != "photo":
                return b"", False, "busy"
            _using.taken = True
            _end(_using, 1.0)
        try:
            process = _start(job, seconds, most)
        except OSError as error:
            log.warning("The camera process did not start (%s)", type(error).__name__)
            return b"", False, "broken"
        if job != "sound":
            _using = process
    answer, why = b"", "slow"
    try:
        while time.monotonic() < deadline:
            if not goes_on():
                why = "stopped"
                break
            try:
                answer = process.communicate(timeout=max(0.01, min(0.5, deadline - time.monotonic())))[0]
                why = ""
                break
            except subprocess.TimeoutExpired:
                pass
    finally:
        if process.poll() is None and why:
            _end(process)
        with _lock:
            if _using is process:                # not when somebody else has the camera by now
                _using = None
    if not why:
        content, sound, why = _understand(answer)
        if content:
            return content, sound, ""
        why = "taken" if getattr(process, "taken", False) else why
    if why not in ("stopped", "taken"):
        log.warning("The camera process gave nothing for a %s (%s)", job, why)
    return b"", False, why


def photo(seconds=8) -> bytes:
    """A .jpg picture, or b"" when there is no camera, it is in use, or it takes longer than `seconds`: nobody waits for a stuck camera."""
    latest = time.monotonic() + seconds
    taking_over = busy()
    picture = _ask("photo", seconds, seconds)[0]
    left = latest - time.monotonic()
    if not picture and taking_over and left >= 3:        # the camera may need a moment after a video was ended
        picture = _ask("photo", left, left)[0]
    return picture


def record(job: str, seconds: int, goes_on) -> tuple:
    """("video" or "sound", so many seconds) -> (content, has sound, why not). goes_on() False ends it at once."""
    return _ask(job, seconds, seconds + (20 if job == "video" else 12), goes_on)


if __name__ == "__main__":
    if os.environ.get("TURTLE_NO_CAMERA"):
        _answer(why="refused")
    _child(sys.argv[1:])
