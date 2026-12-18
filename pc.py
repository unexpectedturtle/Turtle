"""
pc.py - everyday computer jobs: battery, lock, screenshot and closing apps.

Only Windows' own system files are used (through ctypes), so nothing has to be installed.
"""

import ctypes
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


def battery() -> str:
    power = _Power()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)) or power.percent > 100:
        return "I can't read the battery."
    text = f"Your battery is at {power.percent} percent"
    if power.ac == 1:
        return text + ", and it's plugged in."
    if power.seconds not in (0xFFFFFFFF, 0):
        hours, minutes = power.seconds // 3600, power.seconds % 3600 // 60
        return text + f", about {f'{hours} hours ' if hours else ''}{minutes} minutes left."
    return text + ", running on battery."


def lock() -> str:
    return "Locking your laptop." if ctypes.windll.user32.LockWorkStation() else "I couldn't lock the laptop."


def screenshot() -> str:
    """Press Windows + Print Screen: Windows saves the picture in Pictures, Screenshots."""
    press = ctypes.windll.user32.keybd_event
    for key, up in ((0x5B, 0), (0x2C, 0), (0x2C, 2), (0x5B, 2)):
        press(key, 0, up | 1, 0)
    return "Screenshot saved in your Pictures, Screenshots folder."


def windows():
    """Every visible window as (handle, program name, title)."""
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                  ctypes.POINTER(wintypes.DWORD)]
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(handle, _):
        length = user.GetWindowTextLengthW(wintypes.HWND(handle))
        if not length or not user.IsWindowVisible(wintypes.HWND(handle)):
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
