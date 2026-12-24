"""tests/test_security_round_two.py - the second round: the voice check, the settings, forgetting, the log."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import json
import os
import tempfile
import time
import types
from pathlib import Path

import brain
import config
import diary
import main
import memory
import pc
import screen
import settings
import speaker
import store
import tools

# 1. you taught Turtle your voice, and the check doesn't work: then not everybody is you
someone = types.SimpleNamespace(voice_id=None)
someone.knows_voice = lambda: main.Assistant.knows_voice(someone)
lost = lambda: main.Assistant.voice_lost(someone)
assert not speaker.taught() and not lost()                      # never taught: everybody may use Turtle, as before
speaker.VOICEPRINT.write_bytes(b"x")
assert lost()
someone.voice_id = types.SimpleNamespace(voiceprint=[1.0])
assert not lost()
someone.voice_id, config.ONLY_MY_VOICE = None, False
assert not lost()                                               # you switched the check off yourself
config.ONLY_MY_VOICE = True
speaker.VOICEPRINT.unlink()
speaker.SAMPLES.mkdir(parents=True, exist_ok=True)
(speaker.SAMPLES / "one.wav").write_bytes(b"x")
assert lost()                                                   # only the recordings are left
home = brain.Brain(tools.Reminders())
home.ask = lambda *a, **k: {"say": "secret note", "actions": []}
home.stranger = lambda: "voice"
assert home.handle("read my notes")[0] == brain.VOICE_LOST
assert home.handle("what time is it")[0] != brain.VOICE_LOST
home.stranger = None

# 2. the settings
settings.save({"BLOCKED_APPS": ["Steam"], "BLOCKED_SITES": ["tiktok.com"], "KEEP_TALKS": False, "VOICE_MATCH": 0.5} if "VOICE_MATCH" in settings.SCHEMA
              else {"BLOCKED_APPS": ["Steam"], "BLOCKED_SITES": ["tiktok.com"], "KEEP_TALKS": False})
saved = json.loads(settings.FILE.read_text("utf-8"))
settings.FILE.write_text(json.dumps({**saved, "BLOCKED_SITES": ["tiktok.com", "not a site", 5, None]}), "utf-8")
assert settings.load()["BLOCKED_SITES"] == ["tiktok.com"]       # one wrong entry
settings.reset()
assert settings.load() == {"BLOCKED_APPS": ["Steam"], "BLOCKED_SITES": ["tiktok.com"], "KEEP_TALKS": False}
told, choices = [], types.SimpleNamespace(**settings.DEFAULTS)
settings.look_again(choices, told.append, wait=0)
assert choices.BLOCKED_APPS == ["Steam"] and choices.KEEP_TALKS is False and not told
choices.BLOCKED_APPS = ["Discord"]                              # changed by you in the meantime
settings.look_again(choices, told.append, wait=0)
assert choices.BLOCKED_APPS == ["Discord"]
settings.FILE.write_text('{"BLOCKED_APPS": ["Ste', "utf-8")
settings.look_again(choices, told.append, wait=0)
assert len(told) == 1 and "blocked apps" in told[0]
settings.FILE.unlink()
for copy in store.copies(settings.FILE):
    copy.unlink(missing_ok=True)
settings.look_again(choices, told.append, wait=0)
assert len(told) == 1                                           # a new user has no settings: nothing to tell

# 3. "forget everything about me" takes the copies too, and says what stays
import extras
import todo
extras.add_note("the code is 4711"), extras.delete_notes()
todo.add("buy a ring for Anna"), todo.clear()
copies = [config.DATA_DIR / "notes_deleted.json", config.DATA_DIR / "todo_deleted.json"]
assert all(copy.exists() for copy in copies)
extras.add_note("keep me")
said = home.handle("forget everything about me")[0]
assert memory.STAYS in said and not any(copy.exists() for copy in copies) and extras.notes() == ["Keep me"], said

# 6. "Remember all our conversations" is off: old talks don't go to the AI
config.KEEP_TALKS = True
diary.keep("my cat is called Pixel", "Nice name.", "claude")
assert "Pixel" in diary.recall("what is my cat called")
config.KEEP_TALKS = False
assert diary.recall("what is my cat called") == ""
fresh = brain.Brain(tools.Reminders())
fresh.resume()
assert not fresh.history
config.KEEP_TALKS = True

# 9. pictures of the screen that were left behind (in a pretend folder for temporary files)
tempfile.tempdir = isolate.FOLDER
old, new = (Path(tempfile.gettempdir()) / f"turtle-test{os.getpid()}{name}.bmp" for name in ("old", "new"))
old.write_bytes(b"x"), new.write_bytes(b"x")
os.utime(old, (time.time() - 1000,) * 2)
screen.remove_old_pictures()
assert not old.exists() and new.exists()
new.unlink()
print("security round two ok")
