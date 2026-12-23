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

Path.read_text = locked
assert settings.load() == {}
Path.read_text = real
kept = settings.load()
Path.read_text = locked
settings.load()
Path.read_text = real
settings.reset()                                             # "Reset to defaults" right after that: saving works again
settings.save(kept)
assert settings.load() == kept

# a list that can't be read for a second: "add milk" must not turn it into a list with only milk
import extras  # noqa: E402
import telegram_bot  # noqa: E402
import todo  # noqa: E402
import tools  # noqa: E402

todo.add("Call Bob")
extras.add_note("The code is on the fridge")
telegram_bot.change(owner=5, enabled=True)
held = [None]


def held_for_a_second(self, *a, **k):
    if self == held[0]:
        raise PermissionError("in use")
    return real(self, *a, **k)


Path.read_text = held_for_a_second
for name, change in (("todo.json", lambda: todo.add("Buy milk")), ("todo.json", todo.clear), ("notes.json", lambda: extras.add_note("Short")),
                     ("telegram.json", lambda: telegram_bot.change(copy_all=True))):
    held[0], before = config.DATA_DIR / name, (config.DATA_DIR / name).read_bytes()
    try:
        change()
        raise SystemExit(f"{name} was saved without knowing what was in it")
    except OSError:
        pass
    assert held[0].read_bytes() == before, name
    held[0] = None
assert todo.add("Buy milk") and [t["text"] for t in todo.tasks()] == ["Call Bob", "Buy milk"]
assert not list(config.DATA_DIR.glob("todo.bad*")), "nothing was damaged"

# the reminders are only read at the start: what couldn't be read then comes back, and still rings
file = config.DATA_DIR / "held_reminders.json"
first = tools.Reminders(file)
first.add("Take the pills", minutes=30)
first.add("Call Mom", minutes=60)
held[0] = file
late = tools.Reminders(file)
assert late.items == [] and late.add("Tea", minutes=5)
held[0] = None
late.next_look = 0
assert late.pop_due() == [] and [r["text"] for r in late.items] == ["Tea", "Take the pills", "Call Mom"], late.items
assert [r["text"] for r in tools.Reminders(file).items] == ["Tea", "Take the pills", "Call Mom"]
held[0] = file
late = tools.Reminders(file)
held[0] = None
late.add("Water the plants", minutes=90)                     # a new one before it looked again
assert len(late.items) == 4 and len(tools.Reminders(file).items) == 4, late.items
Path.read_text = real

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
for broken in ("[" * 5000, "[1, 2]", "null", '{"movie": 5}', "{"):
    (config.DATA_DIR / "routines.json").write_text(broken, "utf-8")
    assert routines.load() == routines.DEFAULTS, broken[:20]
(config.DATA_DIR / "routines.json").write_text('{"movie": [{"type": "laptop", "do": "volume", "value": 60}]}', "utf-8-sig")
assert "movie" in routines.load()

# damaged: Turtle starts with the defaults, and the old file is kept
settings.FILE.write_text('{"WEATHER_CITY": "Lon', "utf-8")
assert settings.load() == {}
settings.save({"SHOW_MASCOT": True})
assert any("Lon" in copy.read_text("utf-8") for copy in store.copies(settings.FILE) if copy.exists())

# "forget everything about me" also removes every copy
import habits  # noqa: E402
import memory  # noqa: E402
import missed  # noqa: E402
for file, forget in ((memory.FILE, memory.forget_all), (habits._file(), habits.clear), (missed._file(), missed.clear)):
    for copy in store.copies(file):
        copy.write_text("[]", "utf-8")
    forget()
    assert not any(copy.exists() for copy in store.copies(file)), file
print("settings are safe: ok")
