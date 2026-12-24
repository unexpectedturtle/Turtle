"""tests/test_last_bugs.py - blocked apps, settings, a damaged voiceprint, widgets closed with Alt+F4, and small answers."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import os
import wave
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QApplication, QPushButton

import apps
import config
import selfcheck
import settings
import speaker
import store
import sysstats
import tutor
import widgets

# you write "Chrome", Windows says "Google Chrome"
for yours, real in (("Chrome", "Google Chrome"), ("edge", "Microsoft Edge"), ("Code", "Visual Studio Code"), ("Teams", "Microsoft Teams"), ("store", "Microsoft Store"), ("spotify", "Spotify")):
    config.BLOCKED_APPS = [yours]
    assert apps.is_blocked(real), (yours, real)
config.BLOCKED_APPS = ["code", "word", ""]
assert not apps.is_blocked("Barcode Reader") and not apps.is_blocked("WordPad") and not apps.is_blocked("Discord")
config.BLOCKED_APPS = []

for site in ("x.com", "t.me", "x.ai", "example.com"):
    assert settings.clean("BLOCKED_SITES", [site]) == [site]
for city in ("Washington, D.C.", "Coeur d\u2019Alene", "\u0926\u093f\u0932\u094d\u0932\u0940", "Baku", "Bak\u0131", ""):
    assert settings.clean("WEATHER_CITY", city) == city
for wrong in ("Baku<script>", "1234", "a\nb", "x" * 61, "Oslo; rm", "&q=1"):
    try:
        settings.clean("WEATHER_CITY", wrong)
        raise SystemExit(f"accepted: {wrong!r}")
    except ValueError:
        pass
assert settings.clean("OLLAMA_MODEL", "hf.co/bartowski/Llama-GGUF:Q4_K_M")
for key, wrong in (("OLLAMA_MODEL", "../x"), ("OLLAMA_MODEL", "a//b"), ("OLLAMA_MODEL", "a/../b"), ("PIPER_VOICE", "a/b"), ("PIPER_VOICE", "hf.co/x")):
    try:
        settings.clean(key, wrong)
        raise SystemExit(f"accepted: {wrong!r}")
    except ValueError:
        pass

# "Reset to defaults" on a full disk keeps what you blocked
settings.save({"BLOCKED_APPS": ["Chrome"]})
real_write = store.write_json


def full(*a, **k):
    raise OSError(28, "No space left on device")


store.write_json = full
try:
    settings.reset()
except OSError:
    pass
store.write_json = real_write
assert settings.load().get("BLOCKED_APPS") == ["Chrome"]

# a damaged voiceprint, and a recording that was cut off
made = []
voice = speaker.VoiceID.__new__(speaker.VoiceID)
speaker.VoiceID.enroll_from_folder, real_enroll = (lambda self, *a, **k: made.append(1) or 0), speaker.VoiceID.enroll_from_folder
reader = next(name for name in vars(speaker.VoiceID) if "load" in name or "read" in name) if any("load" in n or "read" in n for n in vars(speaker.VoiceID)) else None
speaker.VOICEPRINT.parent.mkdir(parents=True, exist_ok=True)
if reader:
    for bad in (np.zeros(0), np.ones(128) / 128 ** 0.5, np.zeros(256), b"PK\x03\x04 broken"):
        made.clear()
        voice._voiceprint, voice.look_again = None, 0.0
        speaker.VOICEPRINT.write_bytes(bad) if isinstance(bad, bytes) else np.save(open(speaker.VOICEPRINT, "wb"), bad)
        getattr(voice, reader)()
        assert made, (reader, type(bad))
speaker.VoiceID.enroll_from_folder = real_enroll
folder = Path(config.DATA_DIR) / "cut"
folder.mkdir()
with wave.open(str(folder / "a.wav"), "wb") as w:
    w.setnchannels(1), w.setsampwidth(1), w.setframerate(16000), w.writeframes(b"\x01" * 9)
voice.enroll = lambda clips, save=True: len(clips)
assert voice.enroll_from_folder(folder) == 0

# Alt+F4 on a widget: gone from the list, and it opens again
app = QApplication.instance() or QApplication([])
manager = widgets.WidgetManager()
for kind in ("todo", "system"):
    assert manager.create(kind)
    widget = manager.widgets[-1]
    widget.close()
    assert not manager.widgets, kind
    assert manager.create(kind) and manager.widgets[-1] is not widget
    if kind == "system":
        assert not widget.stats._running
    # quitting hides the windows first: they must come back at the next start
    manager.widgets[-1].hide()
    app.closeAllWindows()
    assert [w.kind for w in manager.widgets] == [kind]
    manager.close("all")
for url in ("https://www.notion.so/A+b~c:(d)", "https://notion.so/x?y=1#z"):
    assert widgets._NOTION_LINK.match(url)
assert not widgets._NOTION_LINK.match("https://notion.so.evil.example/x") and not widgets._NOTION_LINK.match('https://notion.so/x" & calc')
manager.data["notion_pages"] = [{"name": "R&D", "url": "https://notion.so/x"}]
assert any("R&&D" in b.text() for b in widgets.NotionWidget(manager).findChildren(QPushButton))

# the graphics card stopped answering: no old numbers
stats = sysstats.SystemStats(interval=9)
stats._gpu, stats._network, stats._top_apps = (lambda: {"gpu": 93.0, "vram": 50.0}), (lambda: (0.0, 0.0)), (lambda: [])
stats.refresh()
assert stats.snapshot()[0]["gpu"] == 93.0
stats._gpu = dict
stats.refresh()
assert not any(key.startswith(("gpu", "vram")) for key in stats.snapshot()[0])

for words in ("what is a virus", "what is a strong password", "what is a phishing email", "what is the padlock", "what is a computer virus"):
    assert tutor.parse(words), words
assert not tutor.parse("what is a banana")

real_read = Path.read_text
Path.read_text = lambda self, *a, **k: (_ for _ in ()).throw(PermissionError(13, "in use")) if self.name == "turtle.log" else real_read(self, *a, **k)
assert "can't read my own log" in selfcheck.report({}) and "no recent errors" not in selfcheck.report({})
Path.read_text = real_read
print("last bugs ok", flush=True)
os._exit(0)
