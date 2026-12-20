"""
store.py - reading and writing Turtle's small JSON files safely.

A damaged file (a crash or power cut while saving, or a typo if you edited it) must never stop
Turtle from starting. The damaged copy is kept next to it as *.bad so nothing is lost.
"""

import json
import logging
import os
import shutil

log = logging.getLogger("turtle.store")


def read_json(path, kind):
    """The file's contents if it holds a `kind` (dict or list), otherwise an empty one."""
    try:
        if not path.exists():
            return kind()
        data = json.loads(path.read_text("utf-8"))
        if isinstance(data, kind):
            return data
    except (OSError, ValueError, RecursionError):
        pass
    log.warning("%s is damaged: starting fresh (the old file is kept as .bad)", path.name)
    try:
        shutil.copyfile(path, path.with_suffix(".bad"))
    except OSError:
        pass
    return kind()


def write_json(path, data):
    """Save in one step, so a crash halfway can't leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".tmp")
    spare.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")
    os.replace(spare, path)
