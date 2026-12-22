"""
phone_files.py - "send my CV to my phone", "send me a screenshot".

What may leave the laptop: documents, pictures, music and videos from your own folders (the same places
files.py searches), never anything whose name looks like a password, key or secret, and nothing over
Telegram's 49 MB. Asking FROM the phone only works after you said "let my phone get my files" at the laptop.
"""

import ctypes
import re
import struct
from ctypes import wintypes
from pathlib import Path

import files
import pc

LIMIT = 49 * 1024 * 1024
# Names are split into words first ("PasswordList" -> "password list"), and every folder above the file counts.
SECRET = re.compile(r"pass ?word|pass ?wd|pass ?code|pass ?phrase|secret|token|credential|seed ?phrase|mnemonic|keepass|bitwarden|"
                    r"\b(?:pass|pwd|logins?|pins?|my ?pins?|seeds?|wallets?|vaults?|keys?|api ?keys?|private|ssh|id rsa|id ed ?25519|env|2 ?fa|otp|recovery)\b")
KEY_FILES = {".kdbx", ".pem", ".key", ".pfx", ".ppk"}


def looks_secret(name: str) -> bool:
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    return bool(SECRET.search(" ".join(re.findall(r"[a-z]+|\d+fa|\d+", name.lower()))))


def _inside(path: Path) -> list:
    """The file's name and the folders it is in, up to your own folder (or its last three folders)."""
    for place in files.places():
        try:
            return list(path.relative_to(place).parts)
        except ValueError:
            continue
    return list(path.parts[-4:])


def sendable(path: Path) -> bool:
    try:
        return (path.is_file() and not path.is_symlink() and path.suffix.lower() in files.SAFE and path.suffix.lower() not in KEY_FILES
                and not any(looks_secret(part) for part in _inside(path)) and 0 < path.stat().st_size <= LIMIT)
    except OSError:
        return False


def find(query: str):
    """(path, None) or (None, why not)."""
    query = query.strip()
    if re.fullmatch(r"(?:my |the )?(?:last|latest|newest) download(?:ed file)?", query, re.I):
        found = [files.newest_download()]
    elif re.fullmatch(r"(?:my |the )?(?:last|latest|newest) screen ?shot", query, re.I):
        folder = pc.screenshots_folder()
        shots = sorted(folder.glob("*.png"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
        found = shots[-1:]
    else:
        found = files.search(re.sub(r"^(?:my|the) ", "", query, flags=re.I))
    for path in found:
        if path and sendable(path):
            return path, None
    if any(found):
        return None, "I found it, but I don't send that kind of file: programs, secrets and very big files stay on the laptop."
    return None, f"I couldn't find a file called {query}."


def whole_screen() -> bytes:
    """A .png picture of the screen, kept only in memory. Empty if Windows refuses (a locked screen)."""
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for library, name, result, arguments in (
            (user, "GetDC", wintypes.HDC, [wintypes.HWND]), (user, "ReleaseDC", ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
            (user, "GetSystemMetrics", ctypes.c_int, [ctypes.c_int]),
            (gdi, "CreateCompatibleDC", wintypes.HDC, [wintypes.HDC]), (gdi, "DeleteDC", wintypes.BOOL, [wintypes.HDC]),
            (gdi, "CreateCompatibleBitmap", wintypes.HBITMAP, [wintypes.HDC, ctypes.c_int, ctypes.c_int]),
            (gdi, "SelectObject", wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]), (gdi, "DeleteObject", wintypes.BOOL, [wintypes.HGDIOBJ]),
            (gdi, "BitBlt", wintypes.BOOL, [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]),
            (gdi, "GetDIBits", ctypes.c_int, [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT])):
        function = getattr(library, name)
        function.restype, function.argtypes = result, arguments
    left, top, width, height = (user.GetSystemMetrics(n) for n in (76, 77, 78, 79))      # all screens together
    if not (0 < width <= 20000 and 0 < height <= 20000):
        return b""
    screen_dc = user.GetDC(None)
    memory_dc, bitmap = gdi.CreateCompatibleDC(screen_dc), gdi.CreateCompatibleBitmap(screen_dc, width, height)
    before = gdi.SelectObject(memory_dc, bitmap)
    try:
        drawn = gdi.BitBlt(memory_dc, 0, 0, width, height, screen_dc, left, top, 0x40CC0020)
        gdi.SelectObject(memory_dc, before)
        header = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, width * height * 4, 0, 0, 0, 0)
        info, pixels = ctypes.create_string_buffer(header, 40), ctypes.create_string_buffer(width * height * 4)
        if not drawn or not gdi.GetDIBits(memory_dc, bitmap, 0, height, pixels, info, 0):
            return b""
        return as_png(width, height, pixels.raw[:width * height * 4])
    finally:
        gdi.DeleteObject(bitmap)
        gdi.DeleteDC(memory_dc)
        user.ReleaseDC(None, screen_dc)


def as_png(width: int, height: int, pixels: bytes) -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    image = QImage(pixels, width, height, width * 4, QImage.Format.Format_RGB32)
    out = QBuffer()
    out.open(QIODevice.OpenModeFlag.WriteOnly)
    return bytes(out.data()) if image.save(out, "PNG") else b""


# ------------------------------------------------------------------ understanding what you said
FILE_WORD = (r"\b(?:files?|documents?|docs?|pdfs?|photos?|pictures?|images?|videos?|songs?|spreadsheets?|excel|presentations?|powerpoint|"
             r"downloads?|screen ?shots?|cv|resume|certificates?|report|invoice|ticket|essay|homework|slides)\b")
def parse(t: str):
    """(do, query) for "send ... to my phone" / "send me ...", or None. Messages and voice notes are not files."""
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", re.sub(r"\s+", " ", t).strip(" .!?"), flags=re.I)
    t = re.sub(r"^(?:hey )?turtle[\s,.!]+(?:(?:please |(?:can|could) you )+)?", "", t, flags=re.I)
    t = re.sub(r" please$", "", t, flags=re.I)
    to = r"(?: (?:to|on) (?:my |the )?(?:phone|telegram(?: bot)?|mobile))"
    if re.fullmatch(r"(?:let|allow) my phone (?:to )?(?:get|fetch|ask for|have) (?:my )?(?:files|files and screenshots)", t, re.I):
        return "files_on", ""
    if re.fullmatch(r"(?:stop letting|don't let|do not let) my phone (?:to )?(?:get|getting|fetch|fetching|have|having) (?:my )?(?:files|files and screenshots)", t, re.I):
        return "files_off", ""
    if re.fullmatch(rf"(?:send|take and send)(?: me)? (?:a )?(?:screen ?shot|picture of (?:my |the )?screen)(?:{to})?"
                    rf"|(?:screen ?shot|take a screen ?shot and send it){to}", t, re.I):
        return "screenshot", ""
    found = (re.fullmatch(rf"(?:send|forward)(?: me)? (?P<q>.+?){to}", t, re.I)
             or re.fullmatch(r"send me (?:the |my )?(?:file|document) (?:called |named )?(?P<q>.+)", t, re.I)
             or re.fullmatch(r"send me (?P<q>(?:my|the) .*?\b(?:file|document|pdf|photo|picture|video|spreadsheet|presentation|download|screen ?shot|cv|resume))", t, re.I))
    if found and re.search(FILE_WORD, found["q"], re.I) and not re.search(r"\b(?:message|text|note|voice|reminders?|timers?|alarms?|saying|that says)\b", found["q"], re.I):
        return "send_file", found["q"]
    return None
