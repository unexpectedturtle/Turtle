"""Import this first in a test: it gives Turtle a throwaway data folder, so tests never
read your settings or memory and never write into your log."""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

if "config" in sys.modules:            # config.py decides where your data is the moment it is loaded
    raise SystemExit("import isolate BEFORE any Turtle module, or this test would use your real data")

FOLDER = tempfile.mkdtemp(prefix="turtle-test-")
os.environ["TURTLE_DATA_DIR"] = FOLDER
atexit.register(shutil.rmtree, FOLDER, ignore_errors=True)

# No window of a test may appear on your screen.
os.environ["QT_QPA_PLATFORM"] = "offscreen"

# No test may reach the internet: only a pretend server on this laptop.
import requests  # noqa: E402
from urllib.parse import urlsplit  # noqa: E402

real_request = requests.sessions.Session.request


def _only_here(self, method, url, *args, **kwargs):
    if urlsplit(str(url)).hostname not in ("127.0.0.1", "localhost"):
        raise requests.ConnectionError("tests never use the internet")
    return real_request(self, method, url, *args, **kwargs)


requests.sessions.Session.request = _only_here


class _NoSearch:
    def __init__(self, *args, **kwargs):
        raise ConnectionError("tests never search the web")


import types as _types  # noqa: E402

sys.modules["ddgs"] = _types.ModuleType("ddgs")             # the web search has its own way to the internet
sys.modules["ddgs"].DDGS = _NoSearch

# No test may ever press keys on the real computer.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config  # noqa: E402

if Path(config.DATA_DIR).resolve() != Path(FOLDER).resolve():
    raise SystemExit(f"tests would use {config.DATA_DIR}")
import pc  # noqa: E402

pc.send_text = lambda text: True
waited = []                      # for which window Turtle would have waited
real_wait_for_window, pc.wait_for_window = pc.wait_for_window, waited.append

# No test may open your files, or look at what you copied.
import clip  # noqa: E402
import files  # noqa: E402

opened = []                      # what would have been opened or shown
files._start = lambda path: opened.append(("open", str(path)))
files._show = lambda path: opened.append(("show", str(path)))
files.places = lambda: []
clip.copied_text = lambda: ("", "Copy some text first.")

# ... or read your screen.
import screen  # noqa: E402

screen.read_front = lambda: ("", "", "I don't see an open window.")

# ... or ask the real AI.
import brain  # noqa: E402


def _no_ai(*args, **kwargs):
    raise RuntimeError("tests never ask the real AI")


real_ask_claude, real_ask_ollama = brain.ask_claude, brain.ask_ollama     # test_brains.py tests these, with a pretend wire
brain.ask_claude = brain.ask_ollama = _no_ai

# ... or press keys, change the volume or brightness, lock the screen, or open a program or a website.
import ctypes  # noqa: E402
import types  # noqa: E402
import webbrowser  # noqa: E402

touched = []                     # keys that would have been pressed
_user32 = ctypes.windll.user32
_user32.keybd_event = lambda *args: touched.append(args[:1])
_user32.LockWorkStation = lambda: touched.append("lock") or 1
os.startfile = lambda target, *args, **kwargs: opened.append(("startfile", str(target)))
webbrowser.open = lambda url, *args, **kwargs: opened.append(("browser", url)) or True

import laptop  # noqa: E402
import media  # noqa: E402

laptop._powershell = lambda command: ""
laptop._asus = lambda *args, **kwargs: 0
media.subprocess = types.SimpleNamespace(          # Chrome is never started
    Popen=lambda command, *args, **kwargs: opened.append(("browser", command[-1])), CREATE_NO_WINDOW=0)

# ... or change the power mode or the keyboard light, close or press something in your windows, start with Windows, or make a sound.
import aura  # noqa: E402
import clicker  # noqa: E402
import sounddevice  # noqa: E402
import startup  # noqa: E402


class _Quiet:
    """Speakers that nobody hears."""
    def __init__(self, *args, **kwargs): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def write(self, block): pass


laptop.set_power_overlay = lambda name: touched.append(("power", name)) or True
laptop.get_power_overlay = lambda: "balanced"
aura.interfaces = lambda: []
real_windows, pc.windows = pc.windows, lambda hidden=False: []          # what is open on your screen makes no difference to a test
clicker.press = lambda handle, name: touched.append(("click", name)) or "none"
startup.enable = startup.disable = lambda: touched.append("start with Windows")
for _name in ("PostMessageW", "SetForegroundWindow"):
    setattr(_user32, _name, lambda *args, _name=_name: touched.append(_name) or 1)
sounddevice.play, sounddevice.OutputStream = lambda *args, **kwargs: None, _Quiet

# A fixed Start menu, so tests give the same answers on any computer (and on GitHub's empty one).
import apps  # noqa: E402
import time as _time  # noqa: E402

apps._cache.update(time=_time.time() + 10 ** 9, apps={
    name: f"Fake.App{number}!App" for number, name in enumerate((
        "notion", "discord", "spotify", "calculator", "visual studio code", "notepad", "command prompt", "windows powershell",
        "terminal", "registry editor", "control panel", "google chrome", "microsoft edge", "word", "excel", "powerpoint",
        "settings", "file explorer", "steam", "whatsapp", "telegram desktop", "task scheduler", "services"))})

# ... or take a picture of your windows, or look where your mouse is.
real_see, screen.see = screen.see, lambda point: ("", [], False, "I don't see an open window.", None)

import phone_files  # noqa: E402

real_whole_screen, phone_files.whole_screen = phone_files.whole_screen, lambda: b""

# ... or switch your camera or microphone on. The camera and the microphone are read by a process of its own,
# which no stub here can reach: TURTLE_NO_CAMERA is what stops it, and _start must be asked for by name.
os.environ["TURTLE_NO_CAMERA"] = "1"
import camera  # noqa: E402


def _no_camera_process(*args, **kwargs):
    raise OSError("tests never start the camera process")


def _no_microphone(*args, **kwargs):
    raise OSError("tests never open the microphone")


real_start, camera._start = getattr(camera, "_start", None), _no_camera_process
real_photo, camera.photo = camera.photo, lambda seconds=8: b""
camera._open = lambda name: (_ for _ in ()).throw(OSError("tests never open the camera"))
camera.names = lambda: []
sounddevice.InputStream = sounddevice.rec = _no_microphone

# ... or look whether you are at the laptop.
pc.locked, pc.last_input, pc.quiet_for = lambda: False, lambda: 0, lambda: 0.0

# ... or ask Windows about the sound.
import laptop  # noqa: E402

laptop.is_muted = lambda: False

# ... or read your messages.
import messages  # noqa: E402

real_waiting, messages.waiting = messages.waiting, lambda app="": ([], "tests never read your messages")

# ... or read the sign-in log, the password count of your account or the USB devices.
import alerts  # noqa: E402

real_wrong_pins, alerts.wrong_pins = alerts.wrong_pins, lambda after: (0, [])
real_bad_password_count, alerts.bad_password_count = alerts.bad_password_count, lambda: 0
real_usb_devices, alerts.usb_devices = alerts.usb_devices, lambda: []
