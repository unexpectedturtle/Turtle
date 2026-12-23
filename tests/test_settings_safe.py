"""Your settings survive a damaged file, a file that is locked for a moment, a file saved by Notepad, and two savers at once."""
import isolate  # noqa: F401  (first: throwaway data folder)
import json
import threading
from pathlib import Path

import config
import routines
import settings
import store

assert str(settings.FILE).startswith(str(config.DATA_DIR))
settings.save({"WEATHER_CITY": "Baku", "SHOW_MASCOT": False})

# locked for a moment while another setting is saved: nothing gets lost
real, tries = Path.read_text, []


def locked_twice(self, *a, **k):
    if self == settings.FILE and len(tries) < 2:
        tries.append(1)
        raise PermissionError("in use")
    return real(self, *a, **k)


Path.read_text = locked_twice
settings.save({"MAX_FOLLOW_UPS": 3})
Path.read_text = real
assert settings.load() == {"WEATHER_CITY": "Baku", "SHOW_MASCOT": False, "MAX_FOLLOW_UPS": 3}, settings.load()

# locked for so long that it can't be read: saying "not saved" is better than losing the rest
def locked(self, *a, **k):
    if self == settings.FILE:
        raise PermissionError("in use")
    return real(self, *a, **k)


Path.read_text = locked
try:
    settings.save({"MAX_FOLLOW_UPS": 5})
    raise SystemExit("saved without knowing the other settings")
except OSError:
    pass
finally:
    Path.read_text = real
assert settings.load() == {"WEATHER_CITY": "Baku", "SHOW_MASCOT": False, "MAX_FOLLOW_UPS": 3}, settings.load()

# another list that could not be read, but can be written a moment later: its old content is kept next to it
import todo  # noqa: E402
todo.add("Call Bob")
held = config.DATA_DIR / "todo.json"


def locked_list(self, *a, **k):
    if self == held:
        raise PermissionError("in use")
    return real(self, *a, **k)


held.with_suffix(".bad").unlink(missing_ok=True)
copyfile, store.shutil.copyfile = store.shutil.copyfile, lambda *a, **k: (_ for _ in ()).throw(PermissionError("in use"))
Path.read_text = locked_list
assert store.read_json(held, list) == []
Path.read_text, store.shutil.copyfile = real, copyfile
store.write_json(held, [])
assert "Call Bob" in held.with_suffix(".bad").read_text("utf-8")
held.with_suffix(".bad").unlink()

# many savers at once
jobs = [threading.Thread(target=settings.save, args=({key: value},)) for key, value in
        (("GREET_ON_WAKE", True), ("KEEP_TALKS", True), ("READ_MESSAGES", True), ("MASCOT_WALKS", True), ("INTERRUPT_BY_VOICE", True), ("VERIFY_WAKE_WORD", True))]
[j.start() for j in jobs], [j.join() for j in jobs]
assert len(settings.load()) == 9, settings.load()

# saved by Notepad or PowerShell with an invisible mark in front
settings.FILE.write_text(json.dumps({"WEATHER_CITY": "London"}), "utf-8-sig")
assert settings.load() == {"WEATHER_CITY": "London"}
todo_file = config.DATA_DIR / "todo.json"
todo_file.write_text('[{"text": "Buy milk", "done": false}]', "utf-8-sig")
assert len(store.read_json(todo_file, list)) == 1 and not todo_file.with_suffix(".bad").exists()
(config.DATA_DIR / "routines.json").write_text('{"movie": [{"type": "laptop", "do": "volume", "value": 60}]}', "utf-8-sig")
assert "movie" in routines.load()

# damaged: Turtle starts with the defaults, and the old file is kept
settings.FILE.write_text('{"WEATHER_CITY": "Lon', "utf-8")
assert settings.load() == {}
settings.save({"SHOW_MASCOT": True})
assert "Lon" in settings.FILE.with_suffix(".bad").read_text("utf-8")
print("settings are safe: ok")
