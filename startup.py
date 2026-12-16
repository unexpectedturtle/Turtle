"""
startup.py - make Turtle start when you log in to Windows (or stop it doing that).

It adds a value named "Turtle" under
    HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
which is the standard per-user startup list (no admin rights needed). You can also see
and switch it off in Task Manager > Startup apps.

Run on its own:   python startup.py on   |   python startup.py off
"""

import sys
import winreg
from pathlib import Path

import config

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Turtle"


def command() -> str:
    """pythonw.exe runs Python WITHOUT a console window: perfect for the background."""
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.exists():
        pythonw = Path(sys.executable)
    return f'"{pythonw}" "{config.PROJECT_DIR / "main.py"}"'


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, NAME)
            return True
    except FileNotFoundError:
        return False


def enable():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, command())


def disable():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, NAME)
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    choice = (sys.argv[1:] or ["status"])[0]
    if choice == "on":
        enable()
    elif choice == "off":
        disable()
    print("Start with Windows:", "ON" if is_enabled() else "OFF")
