"""
phone_files.py - "send my CV to my phone", "send me a screenshot".

What may leave the laptop: documents, pictures, music and videos from your own folders (the same places
files.py searches), never anything whose name looks like a password, key or secret, and nothing over
Telegram's 49 MB. Asking FROM the phone only works after you said "let my phone get my files" (or "let my phone
control my laptop") at the laptop.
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
SECRET = re.compile(r"pass ?word|pass ?wd|pass ?code|pass ?phrase|secret(?!ar)|token|credential|seed ?phrase|mnemonic|keepass|bitwarden|"
                    r"\bparol(?!e)|\bsifr[ae]|\bgizli|passord|passwort|kennwort|geheim|hemmelig|losenord|adgangskode|wachtwoord|mots? ?de ?passe|contrasen|"      # other languages
                    r"\u043f\u0430\u0440\u043e\u043b|\u0441\u0435\u043a\u0440\u0435\u0442|"
                    r"pass ?keys?\b|pin ?[ck]ode|ssh ?key|\b(?:creds?|pwds|psws?|mfa)\b|backup ?code|authenticator|security (?:question|answer)|service ?account|kodeord|salasana|\bhas[l\u0142][oa]\b|"
                    r"\b(?:auth\w*|access|security|reset|login|sms|bank|door|alarm) ?codes?\b|"
                    r"\b(?:pass|pws?|pwd|last ?pass|private ?keys?|logins?|pins?|my ?pins?|seeds?|wallets?|vaults?|keys?|api ?keys?|private|ssh|id rsa|id ed ?25519|env|2 ?fa|otp|recovery|"
                    r"nokkel|nokler|acar(?:lar)?|senhas?)\b")
TICKET = re.compile(r"\b(?:boarding|bus|ski|travel|day|season|train|parking|gym|festival|event|museum|guest|visitor|interrail|eurail) ?pass(?:es)?\b")
KEY_FILES = {".kdbx", ".pem", ".key", ".pfx", ".ppk"}


def looks_secret(name: str) -> bool:
    words = " ".join(re.findall(r"\d+fa|\d+|[^\W\d_]+", " ".join(files._words(name))))             # small letters, without accents
    return bool(SECRET.search(TICKET.sub(" ", words)))


def _inside(path: Path) -> list:
    """The file's name and the folders it is in, up to your own folder (or its last three folders)."""
    for place in files.places():
        try:
            return list(path.relative_to(place).parts)
        except ValueError:
            continue
    return list(path.parts[-4:])


def secret(path: Path) -> bool:
    return path.suffix.lower() in KEY_FILES or any(looks_secret(part) for part in _inside(path))


def sendable(path: Path) -> bool:
    try:
        return (path.is_file() and not path.is_symlink() and path.suffix.lower() in files.SAFE
                and not secret(path) and 0 < path.stat().st_size <= LIMIT)
    except OSError:
        return False


_LAST_DOWNLOAD = re.compile(r"(?:my |the )?(?:last|latest|newest) (?:download(?:ed file)?|file(?: (?:that )?i(?:'ve| have)? downloaded)?)", re.I)


def find(query: str):
    """(path, None) or (None, why not)."""
    query = query.strip()
    if _LAST_DOWNLOAD.fullmatch(query):
        found = [files.newest_download()]
    elif re.fullmatch(r"(?:my |the )?(?:last|latest|newest) screen ?shot", query, re.I):
        found = pc.screenshots()[-1:]
    elif re.fullmatch(r"it|this|that|(?:the|this|that) (?:file|document)", query, re.I):      # "find my CV", then "send it to my phone"
        found = [files.last_found]
        if not files.last_found:
            return None, "Which file do you mean? Say its name."
    else:
        found = files.search(re.sub(r"^(?:my|the) ", "", query, flags=re.I))
    for path in found:
        if path and sendable(path):
            return path, None
    if any(found):
        return None, "I found it, but I don't send that kind of file: programs, secrets and very big files stay on the laptop."
    return None, f"I couldn't find a file called {query}."


SECRETS_OPEN = "A window that may show passwords is open, so I don't take a picture of the screen."


def secrets_on_screen() -> bool:
    """Is there a window that may show passwords, in front, beside it or on a second screen? A minimized one, or one on another
    desktop, doesn't count."""
    import screen
    try:
        titles = [screen.window_in_front()[1]]
    except OSError:
        titles = []
    try:
        titles += [title for handle, _, title in pc.windows() if not ctypes.windll.user32.IsIconic(wintypes.HWND(handle)) and not screen._hidden_by_windows(handle)]
    except OSError:
        pass
    return any(screen.keeps_secrets(title) for title in titles)


def screen_for_phone() -> tuple:
    """(the picture, "") or (b"", why not)."""
    if secrets_on_screen():
        return b"", SECRETS_OPEN
    picture = whole_screen()
    return picture, "" if picture else "I couldn't take a picture of the screen. It may be locked."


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
_THING = (r"(?:files?|documents?|docs?|pdfs?|photos?|pictures?|images?|videos?|songs?|spreadsheets?|excel|presentations?|powerpoint|"
          r"downloads?|screen ?shots?|cv|resume|certificates?|report|invoice|ticket|essay|homework|slides|contract|letter|receipt|thesis|passport|"
          r"diploma|timetable|(?:boarding|bus|ski|train) pass)")
_ENDING = rf"\S.*\.(?:{'|'.join(sorted(ending[1:] for ending in files.SAFE))})"                      # "taxes.pdf"
# "my homework", "the invoice from March"; not "the ticket prices"
_ONE_FILE = re.compile(rf"(?:my|the) (?:\S+ ){{0,5}}?{_THING}(?: (?:from|about|for|of|on|with|in|called|named) .+)?|{_ENDING}", re.I)
_PAPER = re.compile(r"cv|resume|homework|essay|invoice|receipt|contract|ticket|thesis|passport|diploma|timetable|certificate|presentation|spreadsheet|slides", re.I)
_NO_FILE = re.compile(r"\b(?:message|text(?! files?\b| documents?\b)|note|voice|reminders?|timers?|alarms?|saying|that says|(?:weather|news|traffic|battery|status|security|morning|night|overnight) report)\b", re.I)


def seconds(words: str):
    """How long a video or a sound recording is to be: "10", "10s", "5-second", "a minute and a half" -> seconds, or None."""
    import tools
    unit = r"(?=(?:s|secs?|seconds?|mins?|minutes?)\b)"
    t = re.sub(rf"-{unit}", " ", words.lower())          # "5-second", but "forty-five" stays one number
    t = " ".join(re.sub(rf"(\d){unit}(?!s\b)", r"\1 ", t).split()).strip(" .!?")          # "2min"
    if words.strip().startswith("-"):
        return None
    if t == "half a minute":
        return 30
    half = re.fullmatch(r"(.+) minutes? and a half", t)
    if half:
        whole = seconds(f"{half[1]} minutes")
        return whole + 30 if whole is not None else None
    number = re.fullmatch(r"(\d+) ?(?:s|sec|secs)?", t)
    if number:
        return min(int(number[1][:7]), 10 ** 6)          # nobody means more, and a number without end is no error
    if not re.fullmatch(tools._SPAN, t):
        return None
    return round(min(tools._minutes(t) * 60, 10 ** 6))


# the laptop itself, not its camera or its microphone
_ON_THE_LAPTOP = re.compile(r"\b(?:with|from|using|on) (?:(?:my|the) )?(?:laptop|computer|pc)\b(?!'s| (?:web ?cam|camera|microphone|mic))", re.I)


def _recording(t: str, cam: str, device: str, send: str):
    """("video" or "sound", the seconds that were asked for) for a sentence that clearly asks for one, else None."""
    import tools
    number = rf"(?:{tools._NUMBER}|an?)"
    long = (rf"(?:half a minute|{number} minutes? and a half|\d+ ?s\b|"
            rf"{number}[- ]?(?:seconds?|secs?|minutes?|mins?)(?: (?:and )?{number} (?:seconds?|secs?))?)")
    room = r"(?:me|(?:the|my) room)"
    extra = rf"(?:(?: (?:with|from|using|on) {device})|(?: with (?:the )?(?:sound|audio))|(?: (?:for|of) {long})|(?: of {room}))*"
    one = r"(?:(?:a|an|the|another) )?(?:(?:short|quick|new) )?"
    new = r"(?:an? )?"                                          # "send me the 30 second video" is a file you have
    video = (rf"(?:film|record|take|shoot)(?: and send)?(?: me)? {one}(?:{long}(?: long)? )?(?:video|clip){extra}{send}|"
             rf"make(?: and send)?(?: me)? {one}{long}(?: long)? (?:video|clip){extra}{send}|make(?: me)? {one}(?:video|clip) (?:with|using) {cam}{extra}{send}|"
             rf"send(?: me)? {new}{long}(?: long)? (?:video|clip){extra}{send}|"
             rf"send(?: me)? {new}(?:video|clip) (?:with|from) {cam}{extra}{send}|"
             rf"film(?: {room})?(?: with {device})?(?: for {long}){send}|"
             rf"film {room}{extra}{send}")
    heard = r"(?:sound|audio)"
    mic = rf"(?:(?: (?:with|from|using|on) (?:(?:(?:my|the) )?(?:(?:laptop|computer|pc)(?:'s)? )?(?:microphone|mic)|{device}))|(?: (?:for|of) {long}))*"
    sound = (rf"(?:record|take) (?:(?:only|just) )?(?:the )?{heard}(?: only)?{mic}{send}|"
             rf"(?:record {one}|send(?: me)? {new}){long}(?: of)?(?: the)? {heard}{mic}{send}|"
             rf"(?:(?:record|make|take) {one}|send(?: me)? {new}){long} {heard} recording{mic}{send}|"
             rf"(?:record|make|take) {one}{heard} recording{mic}{send}")
    if _ON_THE_LAPTOP.search(t) and re.match(r"(?:send|(?:take|make)(?: and send)?(?: me)? the)\b", t, re.I):
        return None                                             # "take the video from my laptop and send it to me": it is there already
    for do, pattern, usual in (("video", video, 5), ("sound", sound, 10)):
        if re.fullmatch(pattern, t, re.I):
            asked = re.search(long, t, re.I)
            if not asked or re.search(r"\ba second (?:video|clip)\b", t, re.I):          # "take a second video" is another one
                return do, str(usual)
            length = seconds(asked[0])
            return (do, str(length)) if length is not None else None
    return None


# said at the laptop: (video and sound, photo)
ONLY_FOR_THE_PHONE = ("I record video and sound only when you write it to me on your phone, in our Telegram chat.",
                      "I take photos only for your phone. Say: take a photo and send it to my phone.")


def parse(t: str, remote=False):
    """(do, query) for "send ... to my phone" / "send me ...", or None. Messages and voice notes are not files.
    remote: written on the phone, where "get me my CV" can only mean this too."""
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", re.sub(r"\s+", " ", t).strip(" .!?"), flags=re.I)
    t = re.sub(r"^(?:hey )?turtle[\s,.!]+(?:(?:please |(?:can|could) you )+)?", "", t, flags=re.I)
    t = re.sub(r"^(?:no|okay|ok|yes),? (?=send\b)", "", t, flags=re.I)
    t = re.sub(r",? please$", "", t, flags=re.I)
    if remote:
        t = re.sub(r"(?<=\S )send$", "send it", t, flags=re.I)              # "take a screenshot and send"
    to = r"(?: (?:(?:to|on|over|via|by|through) (?:my |the )?(?:phone|telegram(?: bot)?|mobile)|to me))"
    if re.fullmatch(r"(?:let|allow) my phone (?:to )?(?:get|fetch|ask for|have) (?:my )?(?:files|files and screenshots)", t, re.I):
        return "files_on", ""
    if re.fullmatch(r"(?:stop letting|don't let|do not let) my phone (?:to )?(?:get|getting|fetch|fetching|have|having) (?:my )?(?:files|files and screenshots)", t, re.I):
        return "files_off", ""
    laptop = r"(?:(?:my|the|this) (?:laptop|computer|pc)|everything)"
    if re.fullmatch(rf"(?:let|allow) my phone (?:to )?(?:control|use) {laptop}|(?:let|allow) me (?:to )?(?:control|use) {laptop} (?:from|with) my phone", t, re.I):
        return "control_on", ""
    if re.fullmatch(rf"(?:stop letting|don't let|do not let) my phone (?:to )?(?:control|controlling|use|using) {laptop}(?: any ?more)?", t, re.I):
        return "control_off", ""
    cam = r"(?:(?:my |the )?(?:(?:laptop|computer|pc)(?:'s)? )?(?:web ?cam(?:era)?|camera))"
    shot = rf"(?:an? |the )?(?:(?:photo|picture|pic|image|selfie|shot) (?:with|from|through|using|on|of) {cam}|(?:web ?cam|camera) (?:photo|picture|pic|image|shot))"
    device = rf"(?:{cam}|(?:my |the )?(?:laptop|computer|pc))"
    send = rf"(?:,?(?: and| then)* send (?:it|me it|it to me|to me|me)(?:{to})?|{to})?"
    recording = remote and _recording(t, cam, device, send)          # only written on the phone
    if recording:
        return recording
    taken = r"take(?: an?| another)?(?: quick| new)? (?:photo|picture|selfie)(?: of (?:me|(?:my|the) room))?"
    if re.fullmatch(rf"{taken},?(?: and| then)* send (?:it|me it|it to me|to me|me){to}", t, re.I):
        return "photo", ""
    if re.fullmatch(rf"(?:send|take and send)(?: me)? {shot}(?:{to})?|{shot}{to}|take {shot},?(?: and| then)* send (?:it|me it|it to me|to me|me)(?:{to})?", t, re.I) \
            or remote and not (_ON_THE_LAPTOP.search(t) and re.match(r"send\b", t, re.I)) and re.fullmatch(
                                       rf"(?:take|get|give|show)(?: me)? (?:{shot}|{cam})|"
                                       rf"{taken}(?: (?:with|from|using) {device})?{send}|(?:(?:take|send(?: me)?)(?: an?| another)?(?: quick| new)? (?:photo|picture|selfie)|make(?: an?)? (?:photo|selfie))(?: (?:with|from|using) {device})?{send}", t, re.I):
        return "photo", ""
    screen = r"(?:screen ?shot(?: of (?:my |the )?(?:screen|laptop|computer|pc))?|(?:picture|photo|image) of (?:my |the )?(?:(?:laptop|computer|pc)(?:'s)? )?screen)"
    verbs = r"(?:send|take and send|get|give|show)" if remote else r"(?:send|take and send)"
    if re.fullmatch(rf"{verbs}(?: me)? (?:an? |the )?{screen}(?:{to})?|{screen}{to}|take (?:an? |the )?{screen}(?: (?:from|of|on) (?:my |the )?(?:laptop|computer|pc))?,?(?: and| then)* send (?:it|me it|it to me|to me|me)(?:{to})?", t, re.I) \
            or remote and re.fullmatch(r"(?:show|send)(?: me)? (?:my|the) (?:(?:laptop|computer|pc)(?:'s)? )?screen", t, re.I):
        return "screenshot", ""
    shot = r"(?:the |my |this |that )?(?:(?:last|latest|newest) )?screen ?shot"          # "the screenshot, the last screenshot,"
    if re.fullmatch(rf"send(?: me)? {shot}(?:,? {shot})*(?:,?{to})?", t, re.I) and re.search(r"\b(?:this|that|last|latest|newest)\b", t, re.I):
        return "send_file", "the last screenshot"
    found = re.fullmatch(r"send me (?:the |my )?(?:file|document) (?:called |named )(.+)|send me (?:the |my )(?:file|document) (?!(?:from|about|for|of|on|with|in)\b)(.+)", t, re.I)
    if found:
        return "send_file", found[1] or found[2]
    found = re.fullmatch(rf"(?:send|forward)(?: me)? (.+?){to}", t, re.I)
    if found and re.search(rf"\b{_THING}\b|^{_ENDING}$", found[1], re.I) and not _NO_FILE.search(found[1]):
        return "send_file", found[1]
    found = re.fullmatch(r"(?:send me|(?:get|give|bring|show) me|can i (?:have|get|see)) (.+)" if remote else r"send me (.+)", t, re.I)
    if found and _ONE_FILE.fullmatch(found[1]) and not _NO_FILE.search(found[1]):
        return "send_file", found[1]
    found = remote and re.fullmatch(r"send(?: me)? (.+)", t, re.I)          # "send my CV", written on the phone: to whom else?
    if found and _LAST_DOWNLOAD.fullmatch(found[1]):
        return "send_file", "the last download"
    if found and (_ONE_FILE.fullmatch(found[1]) and not _NO_FILE.search(found[1]) or _PAPER.fullmatch(found[1])):
        return "send_file", found[1]
    return None
