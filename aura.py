"""
aura.py - control the ASUS ROG keyboard lights: brightness, colour and light effects.

How it works: the keyboard is a USB/HID device (ASUS vendor id 0x0B05). ASUS's own program,
Armoury Crate, talks to it with small "feature reports"; the open-source G-Helper project
documents the same messages, and this file sends those. It only uses Windows' own system
libraries (hid.dll, setupapi.dll) through ctypes, so there's nothing extra to install.

  brightness(0..3)             off / low / medium / high
  set_colour((r, g, b))        one solid colour
  set_effect("rainbow", ...)   breathing, colour cycle, rainbow, strobe

Try it:   python aura.py red       |    python aura.py brightness 2    |    python aura.py rainbow
"""

import ctypes
import struct
import sys
from ctypes import wintypes

ASUS_VID = 0x0B05
# Keyboard controllers G-Helper lists (this laptop, ROG Strix G16 2025, is 0x19B6).
PIDS = {0x1A30, 0x1854, 0x1869, 0x1866, 0x19B6, 0x1822, 0x1ABE, 0x1B2C, 0x1B6E, 0x1C7A, 0x4B42}
INPUT_ID, AURA_ID = 0x5A, 0x5D

EFFECTS = {"static": 0, "breathing": 1, "colour cycle": 2, "rainbow": 3, "strobe": 10}
SPEEDS = {"slow": 0xE1, "normal": 0xEB, "fast": 0xF5}

COLOURS = {
    "red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255), "white": (255, 255, 255),
    "yellow": (255, 200, 0), "orange": (255, 90, 0), "purple": (150, 0, 255), "violet": (150, 0, 255),
    "pink": (255, 20, 120), "cyan": (0, 255, 255), "teal": (0, 200, 150), "magenta": (255, 0, 255),
    "lime": (120, 255, 0), "gold": (255, 160, 0), "turquoise": (0, 230, 200), "light blue": (60, 160, 255),
    "warm white": (255, 170, 80), "turtle green": (0, 230, 160),
}

# ------------------------------------------------------------------ Windows HID plumbing
_hid = ctypes.WinDLL("hid", use_last_error=True)
_setup = ctypes.WinDLL("setupapi", use_last_error=True)
_kernel = ctypes.WinDLL("kernel32", use_last_error=True)


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class InterfaceData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wintypes.DWORD),
                ("Reserved", ctypes.c_void_p)]


class Attributes(ctypes.Structure):
    _fields_ = [("Size", wintypes.ULONG), ("VendorID", wintypes.USHORT), ("ProductID", wintypes.USHORT),
                ("VersionNumber", wintypes.USHORT)]


class Caps(ctypes.Structure):
    _fields_ = [("Usage", wintypes.USHORT), ("UsagePage", wintypes.USHORT),
                ("InputReportByteLength", wintypes.USHORT), ("OutputReportByteLength", wintypes.USHORT),
                ("FeatureReportByteLength", wintypes.USHORT), ("Reserved", wintypes.USHORT * 17),
                ("Counts", wintypes.USHORT * 10)]


_setup.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setup.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
_setup.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                               wintypes.DWORD, ctypes.c_void_p]
_setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                    wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
_setup.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
_kernel.CreateFileW.restype = ctypes.c_void_p
_kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
_kernel.CloseHandle.argtypes = [ctypes.c_void_p]
_hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetHidGuid.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_INVALID = ctypes.c_void_p(-1).value


def _paths():
    """Every HID interface's path (a long text that Windows uses to open the device)."""
    guid = GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = _setup.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, 0x12)   # present + interface
    found = []
    if info in (None, _INVALID):
        return found
    try:
        index = 0
        while True:
            data = InterfaceData()
            data.cbSize = ctypes.sizeof(InterfaceData)
            if not _setup.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), index, ctypes.byref(data)):
                break
            index += 1
            need = wintypes.DWORD()
            _setup.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(data), None, 0, ctypes.byref(need), None)
            buffer = ctypes.create_string_buffer(need.value)
            struct.pack_into("<I", buffer, 0, 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
            if _setup.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(data), buffer, need.value, None, None):
                found.append(ctypes.wstring_at(ctypes.addressof(buffer) + 4))
    finally:
        _setup.SetupDiDestroyDeviceInfoList(info)
    return found


def _open(path):
    handle = _kernel.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)       # read + write, shared
    return None if handle in (None, _INVALID) else handle


def interfaces():
    """The keyboard's HID interfaces: [(path, product id, usage page, feature report length), ...]."""
    result = []
    for path in _paths():
        if "vid_0b05" not in path.lower():
            continue
        handle = _open(path)
        if handle is None:
            continue
        try:
            attributes = Attributes()
            attributes.Size = ctypes.sizeof(Attributes)
            if not _hid.HidD_GetAttributes(handle, ctypes.byref(attributes)) or attributes.ProductID not in PIDS:
                continue
            preparsed, caps = ctypes.c_void_p(), Caps()
            if _hid.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
                _hid.HidP_GetCaps(preparsed, ctypes.byref(caps))
                _hid.HidD_FreePreparsedData(preparsed)
            if caps.FeatureReportByteLength:
                result.append((path, attributes.ProductID, caps.UsagePage, caps.FeatureReportByteLength))
        finally:
            _kernel.CloseHandle(handle)
    return result


_working = {}     # report id -> (path, length): the interface that accepted it last time


def _send(report_id, messages) -> bool:
    """Send messages (each starts with the report id) to the interface that understands them."""
    candidates = [i for i in interfaces() if i[2] == 0xFF31]      # ASUS's own control interfaces only
    if report_id in _working:
        candidates.sort(key=lambda item: item[0] != _working[report_id])
    for path, _pid, _page, length in candidates:
        handle = _open(path)
        if handle is None:
            continue
        try:
            ok = True
            for message in messages:
                payload = bytearray(length)
                payload[:len(message)] = bytes(message)[:length]
                buffer = (ctypes.c_ubyte * length).from_buffer(payload)
                if not _hid.HidD_SetFeature(handle, buffer, length):
                    ok = False
                    break
            if ok:
                _working[report_id] = path
                return True
        finally:
            _kernel.CloseHandle(handle)
    return False


# ------------------------------------------------------------------ what you can do
def available() -> bool:
    return bool(interfaces())


def brightness(level: int) -> bool:
    """0 = off, 1 = low, 2 = medium, 3 = high."""
    level = max(0, min(3, int(level)))
    return _send(INPUT_ID, [[INPUT_ID, 0xBA, 0xC5, 0xC4, level]])


def _aura(mode, colour, colour2=(0, 0, 0), speed="normal"):
    message = bytearray(17)
    message[0], message[1], message[2] = AURA_ID, 0xB3, 0x00
    message[3] = mode
    message[4:7] = bytes(colour)
    message[7] = SPEEDS[speed]
    message[8] = 0x00
    message[9] = 0x01 if mode == EFFECTS["breathing"] else 0x00
    message[10:13] = bytes(colour2)
    return _send(AURA_ID, [message, [AURA_ID, 0xB5, 0, 0, 0], [AURA_ID, 0xB4]])


def _lamp_colour(colour) -> bool:
    """Newer keyboards (ROG Strix G16 2025) take colours only through the standard USB lighting
    interface (HID LampArray): take control from the keyboard's own effect, then paint every lamp."""
    for path, _pid, page, length in interfaces():
        handle = _open(path) if page == 0x59 else None
        if handle is None:
            continue
        try:
            def report(*data):
                payload = bytearray(length)
                payload[:len(data)] = bytes(data)
                return (ctypes.c_ubyte * length).from_buffer(payload)

            about = report(1)                                       # 1 = "how many lamps do you have?"
            if not _hid.HidD_GetFeature(handle, about, length):
                continue
            last = (about[1] | about[2] << 8) - 1
            if (last >= 0 and _hid.HidD_SetFeature(handle, report(6, 0), length)            # 6, 0 = we decide
                    and _hid.HidD_SetFeature(handle, report(5, 1, 0, 0, last & 255, last >> 8, *colour, 255), length)):
                return True
        finally:
            _kernel.CloseHandle(handle)
    return False


def set_colour(colour) -> bool:
    """One solid colour for the whole keyboard. `colour` is (red, green, blue), each 0-255."""
    r, g, b = (max(0, min(255, int(x))) for x in colour)
    return _lamp_colour((r, g, b)) or _aura(EFFECTS["static"], (r, g, b))


def set_effect(name: str, colour=(0, 230, 160), speed="normal") -> bool:
    if name not in EFFECTS:
        return False
    return _aura(EFFECTS[name], tuple(colour), speed=speed)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        for item in interfaces():
            print(f"{item[0]}\n   product 0x{item[1]:04X}  usage page 0x{item[2]:04X}  feature report {item[3]} bytes")
    elif args[0] == "brightness":
        print("ok" if brightness(int(args[1])) else "failed")
    elif " ".join(args) in COLOURS:
        print("ok" if set_colour(COLOURS[" ".join(args)]) else "failed")
    elif " ".join(args) in EFFECTS:
        print("ok" if set_effect(" ".join(args)) else "failed")
    else:
        print("Try: python aura.py red | python aura.py brightness 2 | python aura.py rainbow")
