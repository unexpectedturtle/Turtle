"""
settings.py - the choices you make in Turtle's Settings window, saved in data/settings.json.

config.py has the defaults; whatever you save here is applied on top of them every time
Turtle starts. Only the settings listed in SCHEMA can be changed this way, and every value is
checked (type and range) before it is used, so a broken or edited file can't do anything odd.
"""

import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

import store

FILE = Path(os.environ.get("TURTLE_DATA_DIR") or Path(__file__).resolve().parent / "data") / "settings.json"

_lock = threading.Lock()
KEPT = ("BLOCKED_APPS", "BLOCKED_SITES", "KEEP_TALKS")          # what protects you stays when you go back to the standard settings

# key: (kind, low, high) for numbers, (kind, choices) for choices
SCHEMA = {
    "GREET_ON_WAKE": ("bool",),
    "ONLY_MY_VOICE": ("bool",),
    "KEEP_TALKS": ("bool",),
    "READ_MESSAGES": ("bool",),
    "VOICE_MATCH": ("float", 0.25, 0.85),
    "FOLLOW_UPS_NEED_NAME": ("bool",),
    "FOLLOW_UP_SECONDS": ("float", 3.0, 20.0),
    "MAX_FOLLOW_UPS": ("int", 0, 12),
    "WAKE_THRESHOLD": ("float", 0.5, 0.99),
    "VERIFY_WAKE_WORD": ("bool",),
    "WHISPER_MODEL": ("choice", ("small.en", "base.en")),    # used from the next start
    "PIPER_VOICE": ("name",),            # a voice file name, e.g. en_GB-alan-medium
    "SPEAKING_RATE": ("float", 0.65, 1.5),   # below 1 = faster
    "CLAUDE_MODEL": ("choice", ("haiku", "sonnet", "opus")),
    "OLLAMA_MODEL": ("name",),           # e.g. qwen3:8b
    "START_WITH_WINDOWS": ("bool",),
    "SHOW_MASCOT": ("bool",),
    "MASCOT_WALKS": ("bool",),
    "INTERRUPT_BY_VOICE": ("bool",),
    "WEATHER_CITY": ("city",),
    "SPEAKING_VOLUME": ("float", 0.1, 1.0),
    "VOICE_EXPRESSION": ("float", 0.0, 1.0),
    "MIC_DEVICE": ("device",),           # None = Windows' default, or a microphone number
    "MIC_NAME": ("label",),              # its name: the numbers change when something is plugged in
    "BLOCKED_APPS": ("list", r"[^\W_][\w .+&'-]{0,39}"),
    "BLOCKED_SITES": ("list", r"[a-z0-9][a-z0-9.-]{0,59}\.[a-z]{2,}"),
}

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,60}$")                       # the voice becomes a file name: no slash
_MODEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_.:\-]|/(?=[A-Za-z0-9])){0,120}$")          # only goes to Ollama: hf.co/someone/a-model:Q4
ONLINE_MODEL = re.compile(r"[:-]cloud$", re.I)          # "gpt-oss:120b-cloud" answers on Ollama's servers: your questions would leave the laptop


def clean(key, value):
    """Return the value if it is allowed for this setting, otherwise raise ValueError."""
    rule = SCHEMA.get(key)
    if rule is None:
        raise ValueError(f"unknown setting {key}")
    kind = rule[0]
    if kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(key)
        return value
    if kind in ("int", "float"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(key)
        if not rule[1] <= value <= rule[2]:            # also refuses "infinity" and "not a number"
            raise ValueError(key)
        return int(value) if kind == "int" else float(value)
    if kind == "choice":
        if value not in rule[1]:
            raise ValueError(key)
        return value
    if kind == "device":
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 255:
            raise ValueError(key)
        return value
    if kind == "list":
        if not isinstance(value, list) or len(value) > 60:
            raise ValueError(key)
        items = []
        for item in value:
            if not isinstance(item, str) or not re.fullmatch(rule[1], item.strip().lower() if key == "BLOCKED_SITES" else item.strip()):
                raise ValueError(key)
            items.append(item.strip().lower() if key == "BLOCKED_SITES" else item.strip())
        return items
    if kind == "city":
        if not isinstance(value, str) or len(value.strip()) > 60 or value.strip() and not (
                value.strip()[0].isalpha() and all(c in " .,'\u2019-" or unicodedata.category(c)[0] in "LM" for c in value.strip())):       # M: the vowel signs of Hindi
            raise ValueError(key)
        return value.strip()
    if kind == "label":
        if not isinstance(value, str) or len(value) > 200 or not value.isprintable():
            raise ValueError(key)
        return value
    if kind == "name":
        if not isinstance(value, str) or not (_MODEL if key == "OLLAMA_MODEL" else _NAME).match(value) or key == "OLLAMA_MODEL" and ONLINE_MODEL.search(value):
            raise ValueError(key)
        return value
    raise ValueError(key)


def load() -> dict:
    """The saved settings (only the valid ones)."""
    good = {}
    for key, value in store.read_json(FILE, dict).items():
        try:
            good[key] = clean(key, value)
        except ValueError:
            if key in KEPT and isinstance(value, list):         # one wrong entry must not unblock all the others
                good[key] = [item for item in value[:60] if _fits(key, item)]
    return good


def _fits(key, item) -> bool:
    try:
        clean(key, [item])
        return True
    except ValueError:
        return False


def look_again(config, tell, use=lambda changed: None, wait=5, tries=60):
    """After the start: tell you when your settings could not be read, because then your blocked apps would open again.
    use: gets the settings that could be read only now."""
    for _ in range(tries):
        saved = load()
        if not store.locked(FILE):
            break
        time.sleep(wait)                 # a backup holds the file
    changed = {key: value for key, value in saved.items() if getattr(config, key, None) == DEFAULTS.get(key) != value}       # not what you changed in the meantime
    unread = store.locked(FILE) or _damaged()
    keep = saved.get("KEEP_TALKS", DEFAULTS.get("KEEP_TALKS"))
    if not unread and config.KEEP_TALKS != keep:             # apply_to() switched it off while nobody knew
        changed["KEEP_TALKS"] = keep
    for key, value in changed.items():
        setattr(config, key, value)
    if changed:
        use(changed)
    if unread:
        tell("I couldn't read your settings, so I use the standard ones and save no new conversations. Please look at your blocked apps and websites in Settings.")


def _damaged() -> bool:
    """At every start, until you save your settings again."""
    try:
        return not isinstance(json.loads(FILE.read_text("utf-8-sig")), dict)
    except FileNotFoundError:
        return False
    except (OSError, ValueError, RecursionError):
        return True


def save(values: dict) -> dict:
    """Check and save settings (adds to what is already saved). Returns what was saved."""
    values = {key: clean(key, value) for key, value in values.items()}
    with _lock:                          # the Settings window and your voice can save at the same moment
        before = load()
        if not before and not store.locked(FILE) and _damaged():        # until now nothing was kept, and the Settings window said so
            values = {"KEEP_TALKS": False, **values}
        saved = {**before, **values}
        store.write_json(FILE, saved)
    return saved


def reset():
    """Back to the standard settings, except what you blocked and whether your talks are saved."""
    with _lock:
        kept = {key: value for key, value in load().items() if key in KEPT}
        if store.locked(FILE):           # what you blocked can't be read now: nothing is deleted
            raise PermissionError(FILE.name)
        if not kept and _damaged():      # perhaps you had switched it off, as in save()
            kept = {"KEEP_TALKS": False}
        if kept:                         # written over it in one step: on a full disk the old file stays
            store.write_json(FILE, kept)
        else:
            FILE.unlink(missing_ok=True)


DEFAULTS = {}     # config.py's own values, kept so "Reset to defaults" can bring them back


def apply_to(namespace):
    """Copy the saved settings on top of config.py's defaults. `namespace` is config's globals()."""
    DEFAULTS.update({key: namespace[key] for key in SCHEMA if key in namespace})
    namespace.update(load())
    if store.locked(FILE) or _damaged():         # perhaps you had switched it off: nothing is kept until that is known
        namespace["KEEP_TALKS"] = False
