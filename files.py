"""
files.py - "find my CV", "open my last download".

Looks only in your own folders (Desktop, Documents, Downloads, Pictures, Music, Videos), only at
file NAMES, never inside the files. Everything stays on the laptop.

Safety: opening a program file would RUN it, and the newest thing in Downloads is often an
installer. So only documents, pictures, music and videos are ever opened. Anything else is just
shown in its folder, and you decide.
"""

import ctypes
import os
import re
import subprocess
import time
import unicodedata
import uuid
from pathlib import Path

FOLDERS = {"desktop": "b4bfcc3a-db2c-424c-b029-7fe99a87c641", "documents": "fdd39ad0-238f-46af-adb4-6c85480369c7",
           "downloads": "374de290-123f-4565-9164-39c4925e467b", "pictures": "33e28130-4e1e-4676-835a-98395c3bc3bb",
           "music": "4bd8d571-6d19-48d3-be97-422220080e43", "videos": "18989b1d-99b5-455b-841c-ab7c74e4ddfc"}
SAFE = {".pdf", ".docx", ".doc", ".odt", ".rtf", ".txt", ".md", ".xlsx", ".xls", ".ods", ".csv", ".pptx", ".ppt", ".odp",
        ".epub", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff", ".mp3", ".wav", ".m4a",
        ".flac", ".ogg", ".mp4", ".mkv", ".mov", ".avi", ".webm"}
KINDS = {"pdf": {".pdf"}, "photo": {".jpg", ".jpeg", ".png", ".heic", ".webp"}, "video": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
         "spreadsheet": {".xlsx", ".xls", ".csv", ".ods"}, "presentation": {".pptx", ".ppt", ".odp"},
         "song": {".mp3", ".wav", ".m4a", ".flac", ".ogg"}, "word": {".docx", ".doc", ".odt", ".rtf"}, "text": {".txt", ".md"}}
KINDS.update(picture=KINDS["photo"], image=KINDS["photo"], excel=KINDS["spreadsheet"], powerpoint=KINDS["presentation"], slide=KINDS["presentation"])
SAME = {"cv": {"cv", "resume"}, "resume": {"cv", "resume"}}
SMALL = {"the", "a", "an", "my", "of", "from", "in", "on", "for", "about", "with", "and", "called", "named"}
SKIP = {"node_modules", "appdata", "__pycache__", "venv", "site-packages", "$recycle.bin"}
UNFINISHED = {".crdownload", ".part", ".tmp", ".download", ".partial"}
DEEPEST = 6
SECONDS = 4.0

last_found = None          # so "open it" works after "find my CV"


def known_folder(name: str) -> Path:
    """Ask Windows where the folder is (it can be inside OneDrive)."""
    guid = (ctypes.c_ubyte * 16)(*uuid.UUID(FOLDERS[name]).bytes_le)
    path = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path)) == 0:
        found = Path(path.value)
        ctypes.windll.ole32.CoTaskMemFree(path)
        return found
    return Path.home() / name.title()


def places() -> list:
    return [known_folder(name) for name in FOLDERS]


def _walk(seconds=SECONDS):
    """Files and folders, the nearest ones first. Gives up after a few seconds."""
    stop = time.monotonic() + seconds
    level = [p for p in places() if p.is_dir()]
    seen = set(level)
    for _ in range(DEEPEST):
        deeper = []
        for folder in level:
            if time.monotonic() > stop:
                return
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                name = entry.name.lower()
                if name.startswith((".", "~$")) or name in SKIP or name == "desktop.ini":
                    continue
                try:
                    is_folder = entry.is_dir(follow_symlinks=False)
                    if entry.is_symlink() or entry.is_junction():
                        continue
                    yield Path(entry.path), is_folder, entry.stat(follow_symlinks=False).st_mtime
                except OSError:
                    continue
                if is_folder and Path(entry.path) not in seen:
                    deeper.append(Path(entry.path))
                    seen.add(Path(entry.path))
        level = deeper


# letters that Unicode doesn't see as a plain letter with something on it
_PLAIN = str.maketrans({"\u0131": "i", "\u0259": "a", "\u00f8": "o", "\u00e6": "ae", "\u00df": "ss", "\u0142": "l", "\u0111": "d", "\u0153": "oe"})


def _words(text) -> list:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)                    # "MyInvoice" -> "My Invoice"
    text = unicodedata.normalize("NFKD", text.lower().translate(_PLAIN))
    return re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c)))        # "Müslüm" is found as "muslum" too


def search(query: str) -> list:
    """The best matches, best first."""
    m = re.fullmatch(rf"(?:(?:the|my|an?) )?({'|'.join(KINDS)}|file|document)s? (?:of|about|from|for|with|on|called|named) (.+)", query.strip(), re.IGNORECASE)
    if m:                                                                # "the photo of the cat" is the cat photo
        found = search(f"{m[2]} {m[1]}")
        if found:
            return found
    said = _words(query)
    said = [word for word in said if word not in SMALL] or said          # "the invoice from march"
    kind, folder_wanted, extra = None, False, []
    while len(said) > 1 or said and said[0] in ("folder", "file", "document", "files"):          # "... pdf file", "... word document"
        last = said[-1].rstrip("s")
        if last not in KINDS and last not in ("folder", "file", "document"):
            break
        folder_wanted = folder_wanted or last == "folder"
        if last in KINDS and not folder_wanted:
            kind = kind or KINDS[last]
        elif last in KINDS:                                               # "the holiday photos folder" may be called just Holiday
            extra.append(said[-1])
        said.pop()
    if not said:
        return []
    scored = []
    for path, is_folder, changed in _walk():
        if folder_wanted and not is_folder or kind and (is_folder or path.suffix.lower() not in kind):
            continue
        name = _words(path.name if is_folder else path.stem)
        joined = "".join(name)
        ending = set() if is_folder else {path.suffix.lower().lstrip(".")}
        points = sum(word in name for word in extra)
        for word in said:
            wanted = SAME.get(word, {word})
            if word in name or word in ending:
                points += 3
            elif wanted & set(name):
                points += 2.8
            elif any(len(w) >= 4 and (w in joined or any(n.startswith(w[:-1]) for n in name)) for w in wanted):
                points += 2
            else:
                break
        else:
            points = points * 10 - max(0, len(name) - len(said)) + (4 if path.suffix.lower() in SAFE else 0)
            scored.append((points, changed, path))
    return [path for _, _, path in sorted(scored, key=lambda s: (s[0], s[1]), reverse=True)]


def newest_download():
    """The file that arrived in Downloads last (not one that is still downloading)."""
    folder, best = known_folder("downloads"), None
    try:
        for entry in os.scandir(folder):
            if entry.is_file() and not entry.name.startswith(".") and entry.name.lower() != "desktop.ini" \
                    and Path(entry.name).suffix.lower() not in UNFINISHED:
                info = entry.stat()
                when = max(info.st_mtime, info.st_ctime)                # a download can keep an old "changed" date
                if best is None or when > best[0]:
                    best = (when, Path(entry.path))
    except OSError:
        return None
    return best and best[1]


# ------------------------------------------------------------------ showing and opening
def _start(path):
    os.startfile(os.path.join(path, "") if os.path.isdir(path) else path)          # "holiday\\": never a holiday.exe beside the folder


def _show(path):
    """Open the folder with this file selected. Nothing is run."""
    subprocess.Popen(f'explorer.exe /select,"{path}"')


def said_name(path: Path) -> str:
    return re.sub(r"[_\-]+", " ", path.name if path.is_dir() else path.stem).strip()


def open_path(path: Path) -> str:
    """Open a document, picture, song, video or folder. Anything else is only shown."""
    global last_found
    last_found = path
    if path.is_dir():
        _start(path)
        return f"Here's the {said_name(path)} folder."
    if path.suffix.lower() in SAFE:
        _start(path)
        return f"Opening {said_name(path)}."
    _show(path)
    return f"{said_name(path)} isn't a document, so I didn't open it. I've shown it in its folder."


def run(action) -> str:
    global last_found
    if action.get("phone") and action.get("do") in ("open", "open_found", "last_download"):          # then "send me a screenshot" would show it
        import phone_files
        path = {"open": lambda: next(iter(search(str(action.get("query") or "").strip())), None), "open_found": lambda: last_found, "last_download": newest_download}[action["do"]]()
        if path and phone_files.secret(path):
            return "That looks like passwords or keys, so I only open it when you ask me at the laptop."
        if path and path.exists():
            return open_path(path)                      # the one that was checked: a second search could find another
        if action["do"] == "open":
            return f"I couldn't find a file called {str(action.get('query') or '').strip()}."
    do, query = action.get("do"), str(action.get("query") or "").strip()
    if do == "downloads":
        _start(known_folder("downloads"))
        return "Here are your downloads."
    if do == "last_download":
        path = newest_download()
        return open_path(path) if path else "Your downloads folder is empty."
    if do == "open_found":
        if last_found is None or not last_found.exists():
            return "Find a file first. For example: find my CV."
        return open_path(last_found)
    found = search(query)
    if not found:
        return f"I couldn't find a file called {query}. I looked in your desktop, documents, downloads, pictures, music and videos."
    if do == "open":
        return open_path(found[0])
    last_found = found[0]
    _show(found[0])
    more = len(found) - 1
    return (f"I found {said_name(found[0])}, in {found[0].parent.name}."
            + (f" {more} more look similar." if more else "") + " Say open it, if that's the one.")


# ------------------------------------------------------------------ understanding what you said
KIND_WORD = r"(?:files?|documents?|folder|pdf|photo|picture|image|video|spreadsheet|excel|presentation|powerpoint)"
NOT_FILES = r"(?:phone|keys?|wallet|way|glasses|location|ip|friends?|mistakes?|errors?|name|password)"


def parse(t: str):
    """A file request as an action, or None."""
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", re.sub(r"\s+", " ", t).strip(" .!?"))
    if re.search(r"\b(?:on|in|with) (?:google|youtube|spotify|chrome|the (?:web|internet))$", t):
        return None
    last = r"(?:the |my )?(?:last|latest|newest|recent|most recent)"
    if re.fullmatch(rf"(?:open|show)(?: me)? {last} (?:download|downloaded file|file i downloaded|thing i downloaded)|"
                    r"open what i (?:just )?downloaded", t):
        return {"type": "file", "do": "last_download"}
    if re.fullmatch(r"(?:open|show)(?: me)? (?:the |my )?downloads?(?: folder)?", t):
        return {"type": "file", "do": "downloads"}
    if re.fullmatch(r"open (?:it|that|this|that file|the file|this file|that one)", t) and last_found is not None:
        return {"type": "file", "do": "open_found"}
    m = re.fullmatch(rf"(open|show|find|locate|search for|look for|where(?:'s| is))(?: me)? (?:(?:the|my|a) )?"
                     rf"(?:(?:file|document|folder) (?:called |named )(.+)|(.+? {KIND_WORD}))", t)
    if m:
        query = m.group(2) or m.group(3)
        apps = r"(?:word|excel|powerpoint|outlook|onenote)"                                                # "open Word and Excel": the programs
        if not re.match(r"(?:new|screen ?shots?)\b", query) and not re.fullmatch(rf"{apps}|(?:[\w ]+ and )?{apps} and {apps}|(?:{apps}|\w+) and {apps}", query):
            return {"type": "file", "do": "open" if m.group(1) in ("open", "show") else "find", "query": query}
    m = re.fullmatch(r"(open|show|find|locate|search for|look for|where(?:'s| is))(?: me)? (?:(?:the|my) )?(?:file )?(\S.*\.[a-z]{1,4}\d?)", t)
    if m and Path(m.group(2)).suffix in SAFE:                                                              # "open notes.txt"
        return {"type": "file", "do": "open" if m.group(1) in ("open", "show") else "find", "query": m.group(2)}
    m = re.fullmatch(r"(?:find|search for|look for|search) my (?:(?:files|computer|laptop|pc|documents|folders) for )?(.+)|"
                     r"search (?:in |on )?my (?:files|computer|laptop|pc|documents|folders) for (.+)", t)
    if m:
        query = m.group(1) or m.group(2)
        if not re.search(rf"\b(?:{NOT_FILES}|virus(?:es)?|malware|viruses and malware)$|^(?:notes?|reminders?|calendar|(?:to-?do |shopping )?list|tasks?|e?mails?|messages?|history) (?:for|about|with)\b", query):
            return {"type": "file", "do": "find", "query": query}
    m = re.fullmatch(r"(open|where(?:'s| is)) my (cv|resume|résumé)", t)
    if m:
        return {"type": "file", "do": "open" if m.group(1) == "open" else "find", "query": m.group(2)}
    return None
