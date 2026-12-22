"""
laptop.py - controls the laptop itself: volume, screen brightness, and on ASUS ROG laptops
the performance mode (Silent / Performance / Turbo) and the keyboard light.

  set_volume(40), change_volume(+10), mute()
  set_brightness(70), change_brightness(-20)
  set_performance_mode("turbo")        ASUS only
  keyboard_light(0)                    ASUS only: 0 = off, 1 = low, 2 = medium, 3 = high

The ASUS parts talk to the same built-in ASUS control (ATKACPI) that Armoury Crate and
G-Helper use. Only these few fixed settings can be changed - nothing else is sent to it.

Try it:   python laptop.py
"""

import ctypes
import struct
import subprocess
import time
from ctypes import wintypes

# ----------------------------------------------------------------------------- volume
VK_VOLUME_MUTE, VK_VOLUME_DOWN, VK_VOLUME_UP = 0xAD, 0xAE, 0xAF


def _press(key, times=1):
    for _ in range(int(times)):
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)
        time.sleep(0.01)


def set_volume(percent: int) -> str:
    """Windows moves volume 2% per key press: go to 0, then up to the wanted level."""
    percent = max(0, min(100, int(percent)))
    _press(VK_VOLUME_DOWN, 50)
    _press(VK_VOLUME_UP, round(percent / 2))
    return f"Volume {percent} percent."


def change_volume(delta: int) -> str:
    _press(VK_VOLUME_UP if delta > 0 else VK_VOLUME_DOWN, max(1, round(abs(delta) / 2)))
    return "Louder." if delta > 0 else "Quieter."


def mute() -> str:
    _press(VK_VOLUME_MUTE)
    return "Muted. Say it again to unmute."


# ----------------------------------------------------------------------------- brightness
def _powershell(command: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                          capture_output=True, text=True, timeout=15,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout.strip()


def get_brightness():
    out = _powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness")
    return int(out.split()[0]) if out and out.split()[0].isdigit() else None


def set_brightness(percent: int) -> str:
    percent = max(10, min(100, int(percent)))         # never almost black: you'd lose the screen
    done = _powershell("$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods; if ($m) { $m | "
                       f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=0; Brightness={percent}}} | "
                       "Out-Null; 'done' }")
    if "done" not in done:
        return "Sorry, I can't change the brightness on this screen."
    return f"Brightness {percent} percent."


def change_brightness(delta: int) -> str:
    current = get_brightness()
    if current is None:
        return "Sorry, I can't change the brightness on this screen."
    if "Sorry" in (answer := set_brightness(current + delta)):
        return answer
    return "Brighter." if delta > 0 else "Dimmer."


# ----------------------------------------------------------------------------- ASUS controls
_IOCTL = 0x0022240C
_DSTS, _DEVS = 0x53545344, 0x53564544        # "read" and "set" methods of the ASUS ACPI control
PERFORMANCE = 0x00120075                      # performance (thermal) mode
KEYBOARD_LIGHT = 0x00050021                   # keyboard backlight brightness
MODES = {"performance": 0, "balanced": 0, "turbo": 1, "silent": 2}


def _asus(method: int, device: int, value: int = 0):
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    handle = kernel32.CreateFileW(r"\\.\ATKACPI", 0xC0000000, 3, None, 3, 0x80, None)
    if not handle or handle == wintypes.HANDLE(-1).value:
        return None
    try:
        args = struct.pack("<II", device, value)
        buffer = struct.pack("<II", method, len(args)) + args
        out, done = ctypes.create_string_buffer(16), wintypes.DWORD()
        ok = kernel32.DeviceIoControl(handle, _IOCTL, buffer, len(buffer), out, 16, ctypes.byref(done), None)
        return struct.unpack("<I", out.raw[:4])[0] if ok else None
    finally:
        kernel32.CloseHandle(handle)


def asus_available() -> bool:
    return _asus(_DSTS, PERFORMANCE) is not None


def get_performance_mode():
    value = _asus(_DSTS, PERFORMANCE)
    return None if value is None else value & 0xFFFF


# Windows' own "Power mode" (Settings > System > Power & battery). Switching it is a documented
# Windows call, and unlike the ASUS call we can read it back to check it worked.
OVERLAYS = {
    "silent": "961cc777-2547-4f9d-8174-7d86181b8a7a",       # Best power efficiency
    "balanced": "00000000-0000-0000-0000-000000000000",     # Balanced
    "performance": "3af9b8d9-7c97-431d-ad78-34a8bfea439f",  # Better performance
    "turbo": "ded574b5-45a0-4f42-8737-46345c09c238",        # Best performance
}


class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


def _guid(text: str) -> "_GUID":
    import uuid
    value = _GUID()
    value.bytes[:] = uuid.UUID(text).bytes_le
    return value


def get_power_overlay():
    """Which Windows power mode is on: 'silent' / 'balanced' / 'performance' / 'turbo' (or None)."""
    try:
        import uuid
        powrprof = ctypes.WinDLL("powrprof")
        current = _GUID()
        powrprof.PowerGetActualOverlayScheme.argtypes = [ctypes.c_void_p]
        if powrprof.PowerGetActualOverlayScheme(ctypes.byref(current)) != 0:
            return None
        text = str(uuid.UUID(bytes_le=bytes(current.bytes)))
        return next((name for name, guid in OVERLAYS.items() if guid == text), None)
    except Exception:
        return None


def set_power_overlay(name: str) -> bool:
    try:
        powrprof = ctypes.WinDLL("powrprof")
        powrprof.PowerSetActiveOverlayScheme.argtypes = [_GUID]
        return powrprof.PowerSetActiveOverlayScheme(_guid(OVERLAYS[name])) == 0 and get_power_overlay() == name
    except Exception:
        return False


MODE_NAMES = {"game": "turbo", "gaming": "turbo", "turbo": "turbo", "silent": "silent", "quiet": "silent",
              "performance": "performance", "balanced": "balanced", "windows": "balanced"}


def set_performance_mode(name: str) -> str:
    """Armoury Crate style modes: turbo (= game mode), performance, balanced, silent."""
    name = MODE_NAMES.get(name.lower().strip())
    if not name:
        return "I can switch to game (turbo), performance, balanced or silent mode."
    asus = _asus(_DEVS, PERFORMANCE, MODES[name]) is not None      # the ASUS fan/power profile
    windows = set_power_overlay(name)                               # Windows' power mode (checked)
    if windows:
        return f"{'Game (turbo)' if name == 'turbo' else name.title()} mode on."
    if asus:
        return (f"I sent the {name} mode to your ASUS laptop, but I can't confirm it took effect. "
                "Check Armoury Crate.")
    return "Sorry, I can't change performance modes on this laptop."


def keyboard_light(level: int) -> str:
    """Keyboard backlight brightness: 0 = off .. 3 = high."""
    level = max(0, min(3, int(level)))
    try:
        import aura
        done = aura.brightness(level)
    except Exception:
        done = False
    if not done:
        done = _asus(_DEVS, KEYBOARD_LIGHT, 0x80 | level) is not None      # older ASUS laptops
    if not done:
        return "Sorry, I can't control the keyboard light on this laptop."
    return "Keyboard light off." if level == 0 else f"Keyboard light {['', 'low', 'medium', 'high'][level]}."


def keyboard_colour(name: str) -> str:
    import aura
    rgb = aura.COLOURS.get(name)
    if rgb is None:
        return "I know these keyboard colours: " + ", ".join(sorted(aura.COLOURS)) + "."
    if aura.set_colour(rgb):
        return f"Keyboard {name}."
    return "Sorry, I couldn't change the keyboard colour."


def keyboard_effect(name: str) -> str:
    import aura
    if aura.set_effect(name):
        return f"Keyboard {name}."
    return "Sorry, I couldn't change the keyboard lights."


if __name__ == "__main__":
    print("Brightness:", get_brightness())
    print("ASUS controls:", asus_available(), "- performance mode value:", get_performance_mode())
