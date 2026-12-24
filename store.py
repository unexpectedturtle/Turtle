"""
store.py - reading and writing Turtle's small JSON files safely.

A damaged file (a crash or power cut while saving, or a typo if you edited it) must never stop
Turtle from starting. The damaged copy is kept next to it as *.bad so nothing is lost.
"""

import json
import logging
import os
import threading
import time
import shutil

log = logging.getLogger("turtle.store")


_mine = threading.local()           # .locked: files that this thread could not read the last time, because another program held them


def _locked() -> set:
    if not hasattr(_mine, "locked"):
        _mine.locked = set()
    return _mine.locked


def locked(path) -> bool:
    return path in _locked()


def trust(path):
    """The caller knows everything that is in this file: it may save, whichever part of Turtle could not read it before."""
    _locked().discard(path)


_seen = threading.local()           # the lists this request could not read or save, because another program held them
NAMES = {"todo.json": "your to-do list", "notes.json": "your notes", "calendar.json": "your calendar", "memory.json": "my memory"}


def start_watching():
    _seen.names = []


def _in_use(path):
    if path.name in NAMES and NAMES[path.name] not in getattr(_seen, "names", []):
        _seen.names = [*getattr(_seen, "names", []), NAMES[path.name]]


def held() -> str:
    """What to say when a list was in use since start_watching(): "it is empty" or "done" would not be true. "" if all went well."""
    names = getattr(_seen, "names", [])
    return f"Another program is using {' and '.join(names)} right now. Please try again in a moment." if names else ""


def read_json(path, kind):
    """The file's contents if it holds a `kind` (dict or list), otherwise an empty one."""
    try:
        if not path.exists():
            _locked().discard(path)
            return kind()
        for attempt in range(8):
            try:
                text = path.read_text("utf-8-sig")            # Notepad may put an invisible mark in front
                break
            except PermissionError:              # Windows: the file is being replaced this very moment. That is not damage: wait.
                if attempt == 7:
                    _locked().add(path)
                    _in_use(path)
                    log.warning("%s is in use by another program: it can't be read now", path.name)
                    return kind()
                time.sleep(0.02 * (attempt + 1))
        _locked().discard(path)
        data = json.loads(text)
        if isinstance(data, kind):
            return data
    except (OSError, ValueError, RecursionError):
        pass
    log.warning("%s is damaged: starting fresh (the old file is kept as .bad)", path.name)
    try:
        _keep_aside(path)
    except OSError:
        pass
    return kind()


def copies(path) -> list:
    """Where unread contents are kept: tasks.bad, tasks.bad2 ... and what a power cut left behind while saving. Who forgets a file must delete these too."""
    return [*_places(path), *path.parent.glob(f"{path.stem}.*.tmp")]


def _places(path) -> list:
    return [path.with_suffix(f".bad{number}") for number in ("", 2, 3, 4, 5)]


def _keep_aside(path):
    """A copy next to the file. An older copy with something else in it stays."""
    places = _places(path)
    for place in places:
        if not place.exists():
            break
        if place.read_bytes() == path.read_bytes():
            return
    shutil.copyfile(path, place)


def try_write_json(path, data) -> bool:
    """For what must go on in any case (an alarm rings, a question is answered): a full disk or a locked file is only written in the log."""
    try:
        write_json(path, data)
        return True
    except OSError as error:
        log.error("%s could not be saved: %s", path.name, error)
        return False


def write_json(path, data):
    """Save in one step, so a crash halfway can't leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path in _locked() and path.exists():       # `data` was made without knowing what is in the file: saving it would lose that
        _in_use(path)
        raise PermissionError(f"{path.name} is in use")
    spare = path.with_name(f"{path.stem}.{os.getpid()}.{threading.get_ident()}.tmp")      # two threads never share a spare file
    try:
        spare.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
    except Exception:                            # a full disk: no half copy of your data stays behind
        spare.unlink(missing_ok=True)
        raise
    for attempt in range(8):
        try:
            os.replace(spare, path)
            return
        except PermissionError:                  # Windows: someone is reading the file this very moment; try again
            if attempt == 7:
                spare.unlink(missing_ok=True)
                _in_use(path)
                raise
            time.sleep(0.02 * (attempt + 1))
