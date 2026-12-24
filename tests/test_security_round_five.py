"""tests/test_security_round_five.py - a settings file that can't be read, copies that nobody deletes, the practice lab's page, and an "offline" model that isn't."""

import isolate

import http.client
import json
import os
import types
from pathlib import Path

import config
import lab
import memory
import settings
import settings_ui
import store

# 1. "Remember all our conversations" was switched off, and now the file can't be read: nothing is kept until it can
real_locked, told = store.locked, []
standard = {**settings.DEFAULTS, "KEEP_TALKS": True}


def start():
    """What config.py does at every start."""
    names = dict(standard)
    settings.apply_to(names)
    return types.SimpleNamespace(**names)


assert start().KEEP_TALKS is True                                    # no file yet: the standard
settings.save({"KEEP_TALKS": False})
assert start().KEEP_TALKS is False
for saved, after in ((False, False), (True, True), (None, True)):
    settings.FILE.write_text(json.dumps({"VOICE_MATCH": 0.5, **({} if saved is None else {"KEEP_TALKS": saved})}), "utf-8")
    real_read, Path.read_text = Path.read_text, lambda self, *a, **k: (_ for _ in ()).throw(PermissionError(13, "in use")) if self == settings.FILE else real_read(self, *a, **k)
    now = start()                                                    # a backup holds it
    assert now.KEEP_TALKS is False, saved
    Path.read_text = real_read
    settings.look_again(now, told.append, wait=0)
    assert now.KEEP_TALKS is after and now.VOICE_MATCH == 0.5 and not told, (saved, now.KEEP_TALKS, told)
settings.FILE.write_text('{"KEEP_TALKS": fal', "utf-8")
now = start()
settings.look_again(now, told.append, wait=0)
assert now.KEEP_TALKS is False and len(told) == 1 and "conversations" in told[0] and "blocked apps" in told[0], (now.KEEP_TALKS, told)
settings.save({"VOICE_MATCH": 0.6})                                  # the Settings window showed it as off, and saves only what you changed
assert start().KEEP_TALKS is False
settings.FILE.write_text('{"KEEP_TALKS": fal', "utf-8")
settings.reset()                                                     # back to the standard settings: this stays off, as if the file could be read
assert start().KEEP_TALKS is False
settings.FILE.write_text('{"KEEP_TALKS": fal', "utf-8")
settings.save({"KEEP_TALKS": True})                                  # you ticked it
assert start().KEEP_TALKS is True

# 2. "forget everything" finds the spare files too, and a full disk leaves none
memory.add_fact("my cat is called Pixel")
for left in (config.DATA_DIR / "memory.4711.99.tmp", config.DATA_DIR / "memory.bad2"):
    left.write_text('{"facts": ["my cat is called Pixel"]}', "utf-8")
other = config.DATA_DIR / "notes.4711.99.tmp"
other.write_text("[]", "utf-8")
assert memory.forget_all()
assert not [path.name for path in Path(config.DATA_DIR).glob("memory*") if "Pixel" in path.read_text("utf-8")]
assert other.exists()                                                # your notes stay
real_write = Path.write_text


def full(self, text, *rest, **more):
    real_write(self, text[:10], *rest, **more)
    raise OSError(28, "No space left on device")


Path.write_text = full
try:
    store.write_json(config.DATA_DIR / "try.json", {"secret": "x" * 50})
    raise SystemExit("a full disk must be told")
except OSError:
    pass
finally:
    Path.write_text = real_write
assert not list(Path(config.DATA_DIR).glob("try.*")), list(Path(config.DATA_DIR).glob("try.*"))

# 3. a script on the practice lab's page can run (that is the lesson), but reaches nothing else on this laptop
practice = lab.Lab()
practice.start(port=0)
for path in ("/", "/search?q=%3Cscript%3Ealert(1)%3C/script%3E", "/login", "/admin", "/nothing", "/robots.txt"):
    line = http.client.HTTPConnection("127.0.0.1", practice.server.server_address[1], timeout=5)
    line.request("GET", path)
    rules = dict(rule.strip().split(" ", 1) for rule in (line.getresponse().getheader("Content-Security-Policy") or "").split(";") if " " in rule.strip())
    assert rules.get("default-src") == rules.get("form-action") == "'none'" and rules.get("script-src") == "'unsafe-inline'" and "connect-src" not in rules, (path, rules)
    line.close()
practice.stop()

# 4. the "offline" model answers on this laptop, not on somebody's server
for name in ("gpt-oss:120b-cloud", "qwen3-coder:480b-cloud", "glm-4.6:cloud", "GPT-OSS:20B-Cloud"):
    try:
        settings.clean("OLLAMA_MODEL", name)
        raise SystemExit(f"{name} is not offline")
    except ValueError:
        pass
for name in ("qwen3:8b", "llama3.2:3b", "hf.co/bartowski/Llama-GGUF:Q4_K_M", "cloudy:7b", "my-cloud-model:8b"):
    assert settings.clean("OLLAMA_MODEL", name) == name


class Reply:
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, *args):
        return json.dumps({"models": [{"name": "qwen3:8b"}, {"name": "gpt-oss:120b-cloud"}, {"name": "renamed:latest", "remote_host": "https://ollama.com:443"}]}).encode()


settings_ui.urllib.request.urlopen = lambda *args, **more: Reply()
assert settings_ui.installed_ollama_models() == ["qwen3:8b"], settings_ui.installed_ollama_models()
print("security round five: ok")
