"""
Quick tests that need no microphone, internet or AI.

Run:  python tests/test_basics.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: F401,E402  (must come before any Turtle module)
import brain  # noqa: E402
import config  # noqa: E402
import tools  # noqa: E402
from main import strip_wake_words  # noqa: E402
from voice import clean_for_speech  # noqa: E402


def test_parse_reply():
    assert brain.parse_reply('{"say": "Hi!", "actions": []}') == {"say": "Hi!", "actions": []}
    fenced = '```json\n{"say": "Opening.", "actions": [{"type": "open_app", "name": "notion"}]}\n```'
    assert brain.parse_reply(fenced)["actions"][0]["name"] == "notion"
    assert brain.parse_reply("Sure! Paris.")["say"] == "Sure! Paris."          # not JSON: say it
    assert brain.parse_reply('{"say": "x", "actions": "oops"}')["actions"] == []  # bad actions ignored


def test_quick_reply():
    assert tools.quick_reply("What time is it?")[0].startswith("It's")
    assert tools.quick_reply("Open notion, please.")[1] == [{"type": "open_app", "name": "notion"}]
    assert tools.quick_reply("thanks turtle")[1] == [{"type": "sleep"}]
    assert tools.quick_reply("What is the capital of France?") is None


def test_reminders(tmp=config.DATA_DIR / "test_reminders.json"):
    r = tools.Reminders(tmp)
    assert "remind you at" in r.add("stretch", minutes=0)
    assert r.pop_due()[0]["text"] == "stretch"
    assert "3:30 PM" in r.add("call mom", at="15:30")
    assert "call mom" in r.describe()
    notes, sleep, replace = tools.run_actions([{"type": "clear_reminders"}, {"type": "sleep"}], r)
    assert sleep and r.describe() == "none"
    tmp.unlink()


def test_text_helpers():
    assert strip_wake_words("Hey Turtle, what's up?") == "what's up?"
    assert clean_for_speech("**Bold** and https://example.com 🎉 done") == "Bold and done"


def test_version_matches_changelog():
    import config, re
    said = tools.quick_reply("what version are you")
    assert said and config.VERSION in said[0]
    for words in ("version", "which version are you", "what version is this"):
        assert tools.quick_reply(words), words
    head = re.search(r"^## (?:Unreleased \(will be )?(\d+\.\d+\.\d+)", (config.PROJECT_DIR / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert head and head.group(1) == config.VERSION, (head and head.group(1), config.VERSION)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print(f"passed: {name}")

# ---- whatever the AI sends back, Turtle copes
import brain as _brain
for junk in (None, [], [1, 2], 7, "just text", {"say": None, "actions": None}, {"say": 5, "actions": "x"}, {"say": "hi", "actions": [None, 3, {"type": "sleep"}]}):
    fixed = _brain.tidy(junk)
    assert isinstance(fixed["say"], str) and isinstance(fixed["actions"], list) and all(isinstance(a, dict) for a in fixed["actions"]), (junk, fixed)
assert _brain.tidy({"say": "hi", "actions": [None, {"type": "sleep"}]}) == {"say": "hi", "actions": [{"type": "sleep"}]}
print("AI reply cleanup: ok")

# ---- a file being replaced while it is read is not "damaged" (this once wiped the Telegram link in tests)
import json as _json, pathlib as _pl, tempfile as _tmp, threading as _th, store as _store
_dir = _pl.Path(_tmp.mkdtemp(prefix="turtle-race-"))
_file = _dir / "x.json"
_store.write_json(_file, {"owner": 1})
_stop = []
def _writer():
    while not _stop:
        _store.write_json(_file, {"owner": 1})
_t = _th.Thread(target=_writer); _t.start()
try:
    for _ in range(1500):
        assert _store.read_json(_file, dict) == {"owner": 1}
finally:
    _stop.append(1); _t.join()
assert not list(_dir.glob("*.bad")), list(_dir.glob("*.bad"))
print("read while replaced: ok")
