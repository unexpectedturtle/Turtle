"""
pc.py - everyday computer jobs: battery, lock, screenshot and closing apps.

Only Windows' own system files are used (through ctypes), so nothing has to be installed.
"""

import ctypes
import os
import time
import uuid
from ctypes import wintypes
from pathlib import Path

# Never closed, whatever anyone says.
PROTECTED = {"explorer", "python", "pythonw", "winlogon", "csrss", "lsass", "services", "svchost", "dwm",
             "taskmgr", "windows security", "securityhealthsystray", "system"}
# What you say -> what Windows calls the program.
PROGRAMS = {"google chrome": "chrome", "word": "winword", "powerpoint": "powerpnt", "edge": "msedge",
            "microsoft edge": "msedge", "vs code": "code", "visual studio code": "code", "outlook": "olk"}


class _Power(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                ("saver", ctypes.c_ubyte), ("seconds", wintypes.DWORD), ("full", wintypes.DWORD)]


def power():
    """(battery percent or None, plugged in?)"""
    state = _Power()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(state)) or state.percent > 100:
        return None, True
    return state.percent, state.ac == 1


# ------------------------------------------------------------------ who touched the keys (for guard.py)
_own = [0, 0]                    # Windows' clock at Turtle's own last key presses: from, to
_pressing = []                   # not empty while Turtle is pressing: a long text takes a moment


class own_keys:
    """`with own_keys():` around every key Turtle presses itself, so that the guard doesn't take it for a stranger."""
    def __enter__(self):
        now = ctypes.windll.kernel32.GetTickCount()
        if not _pressing:
            _own[:] = [now if (now - _own[1]) & 0xFFFFFFFF > 1000 else _own[0], now]
        _pressing.append(1)

    def __exit__(self, *args):
        _own[1] = ctypes.windll.kernel32.GetTickCount()
        _pressing.pop()


def is_own_input(tick: int) -> bool:
    """Was the last key at this moment pressed by Turtle?"""
    until = ctypes.windll.kernel32.GetTickCount() if _pressing else _own[1]
    return (tick - _own[0] + 50) & 0xFFFFFFFF <= ((until - _own[0]) & 0xFFFFFFFF) + 200


def last_input() -> int:
    """Windows' clock when a key or the mouse was last touched. Not which key: Windows doesn't say, and Turtle doesn't ask."""
    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
    last = Last(ctypes.sizeof(Last), 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last))
    return last.time


def locked() -> bool:
    """Is the sign-in screen showing?"""
    wts, found, size = ctypes.WinDLL("wtsapi32"), ctypes.c_void_p(), wintypes.DWORD()
    if not wts.WTSQuerySessionInformationW(None, wintypes.DWORD(0xFFFFFFFF), 25, ctypes.byref(found), ctypes.byref(size)):      # WTSSessionInfoEx, this session
        return False
    try:
        return size.value >= 20 and ctypes.string_at(found.value, 20)[16:20] == bytes(4)                    # 0: locked, 1: not
    finally:
        wts.WTSFreeMemory(found)


def battery() -> str:
    power = _Power()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)) or power.percent > 100:
        return "I can't read the battery."
    text = f"Your battery is at {power.percent} percent"
    if power.ac == 1:
        return text + ", and it's plugged in."
    if power.seconds not in (0xFFFFFFFF, 0):
        hours, minutes = power.seconds // 3600, power.seconds % 3600 // 60
        parts = [f"{number} {unit}{'s' * (number != 1)}" for number, unit in ((hours, "hour"), (minutes, "minute")) if number or unit == "minute" and not hours]
        return text + f", about {' and '.join(parts)} left."
    return text + ", running on battery."


def lock() -> str:
    return "Locking your laptop." if ctypes.windll.user32.LockWorkStation() else "I couldn't lock the laptop."


SHOT_SAVED, SHOT_SHOWN = "Screenshot saved in your Pictures, Screenshots folder.", "Here's your last screenshot."


def screenshot() -> str:
    """Press Windows + Print Screen: Windows saves the picture in Pictures, Screenshots."""
    press = ctypes.windll.user32.keybd_event
    with own_keys():
        for key, up in ((0x5B, 0), (0x2C, 0), (0x2C, 2), (0x5B, 2)):
            press(key, 0, up | 1, 0)
    return SHOT_SAVED


class _Keys(ctypes.Structure):
    _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("extra", ctypes.c_size_t), ("pad", ctypes.c_ubyte * 8)]


class _Input(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_ulong), ("keys", _Keys)]


# Dictated words must never land in a place that runs them as commands.
TERMINALS = ("consolewindowclass", "cascadia_hosting_window_class", "virtualconsoleclass", "mintty", "putty")


def front_window():
    """(window class, title) of whatever has the keyboard."""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(user32.GetForegroundWindow())
    kind, title = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(handle, kind, 256)
    user32.GetWindowTextW(handle, title, 256)
    return kind.value, title.value


def front_handle() -> int:
    """Which window has the keyboard, as a number (0: none). Its title is not looked at."""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    return user32.GetForegroundWindow() or 0


def wait_for_window(before: int):
    """Until another window than `before` is in front (5 seconds at most), and a moment more, so it is drawn."""
    end = time.monotonic() + 5
    while front_handle() in (0, before) and time.monotonic() < end:
        time.sleep(0.1)
    time.sleep(1.5)


def front_is_mine() -> bool:
    """Is one of Turtle's own windows in front? (Typing into it would just lose the words.)"""
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    owner = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(ctypes.c_void_p(user32.GetForegroundWindow()), ctypes.byref(owner))
    return owner.value == os.getpid()


def send_text(text: str) -> bool:
    """Type the characters into the window in front. There is never an Enter key."""
    units = text.encode("utf-16-le")
    events = []
    for i in range(0, len(units), 2):
        code = units[i] | units[i + 1] << 8
        for flags in (0x4, 0x4 | 0x2):          # unicode key down, then up
            events.append(_Input(1, _Keys(0, code, flags, 0, 0)))
    array = (_Input * len(events))(*events)
    with own_keys():
        return ctypes.windll.user32.SendInput(len(events), array, ctypes.sizeof(_Input)) == len(events)


def type_text(text: str) -> str:
    text = "".join(c for c in str(text) if c.isprintable())[:500].strip()
    if not text:
        return "Say it in one sentence, for example: type hello."
    if front_is_mine():
        return "Click where you want the words first."
    kind, title = front_window()
    if kind.lower() in TERMINALS or any(w in title.lower() for w in ("powershell", "command prompt", "terminal")):
        return "I don't type into terminal windows."
    if not send_text(text + " "):
        return "Windows didn't let me type there."
    return ""


def quiet_for() -> float:
    """Seconds since you last touched the mouse or keyboard (Windows only says when, not what)."""
    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
    last = Last(ctypes.sizeof(Last), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - last.time) & 0xFFFFFFFF) / 1000


def busy_screen() -> bool:
    """True while a full-screen app, game or presentation is in front."""
    state = ctypes.c_int(0)
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return False
    return state.value in (2, 3, 4)          # full screen, full-screen game, presentation


def screenshots_folder() -> Path:
    """Where Windows + Print Screen saves (it can be inside OneDrive, so ask Windows)."""
    guid = (ctypes.c_ubyte * 16)(*uuid.UUID("b7bede81-df94-4682-a7d8-57a52620b86f").bytes_le)
    path = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) == 0:
        found = Path(path.value)
        ctypes.windll.ole32.CoTaskMemFree(path)
        return found
    return Path.home() / "Pictures" / "Screenshots"


def screenshots() -> list:
    """Your screenshots, the newest one last."""
    folder = screenshots_folder()
    pictures = [p for p in folder.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg")] if folder.is_dir() else []
    return sorted(pictures, key=lambda p: p.stat().st_mtime)


def open_screenshot(folder_only=False) -> str:
    """Show the newest screenshot, or the folder. Only picture files are ever opened."""
    folder = screenshots_folder()
    if not folder.is_dir():
        return "You don't have a screenshots folder yet."
    pictures = screenshots()
    if folder_only or not pictures:
        os.startfile(folder)
        return "Here are your screenshots."
    os.startfile(pictures[-1])
    return SHOT_SHOWN


def show_desktop() -> str:
    """Minimise everything (Windows + M). Nothing is closed, so nothing is lost."""
    press = ctypes.windll.user32.keybd_event
    with own_keys():
        for key, flags in ((0x5B, 1), (0x4D, 0), (0x4D, 2), (0x5B, 3)):
            press(key, 0, flags, 0)
    return "I've minimised your windows. To close one app, say close and its name."


def windows(hidden=False):
    """Every visible window as (handle, program name, title). hidden: also what an app keeps out of sight (closed to the tray)."""
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD)]
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(handle, _):
        length = user.GetWindowTextLengthW(wintypes.HWND(handle))
        if not length or not (hidden or user.IsWindowVisible(wintypes.HWND(handle))):
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user.GetWindowTextW(wintypes.HWND(handle), title, length + 1)
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(pid))
        program = ""
        process = kernel.OpenProcess(0x1000, False, pid.value)       # "tell me its name", nothing more
        if process:
            path = ctypes.create_unicode_buffer(520)
            size = wintypes.DWORD(520)
            if kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                program = Path(path.value).stem.lower()
            kernel.CloseHandle(process)
        found.append((handle, program, title.value))
        return True

    user.EnumWindows(each, 0)
    return found


def matching(name: str, open_windows) -> list:
    """The windows that belong to the app called `name`."""
    name = name.lower().strip()
    program = PROGRAMS.get(name, name.replace(" ", ""))
    if name in ("file explorer", "explorer", "windows explorer"):         # open folders only: the desktop and the taskbar are explorer too
        return [handle for handle, stem, title in open_windows if stem == "explorer" and title.lower().endswith((" - file explorer", " \u2013 file explorer"))]
    if name in PROTECTED or program in PROTECTED:
        return []
    picked = []
    for handle, stem, title in open_windows:
        label = title.lower()
        if stem in PROTECTED:
            continue
        if stem == program or label == name or label.endswith((f" - {name}", f" — {name}")):
            picked.append(handle)
    return picked


def close_app(name: str) -> str:
    """Ask the app's windows to close, like clicking the X: unsaved work still gets its "Save?" question."""
    handles = matching(name, windows())
    if not handles:
        return f"I don't see {name} open."
    for handle in handles:
        ctypes.windll.user32.PostMessageW(wintypes.HWND(handle), 0x0010, 0, 0)       # WM_CLOSE
    return f"Closing {name}."
