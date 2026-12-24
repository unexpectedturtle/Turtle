"""
settings.py - the choices you make in Turtle's Settings window, saved in data/settings.json.

config.py has the defaults; whatever you save here is applied on top of them every time
Turtle starts. Only the settings listed in SCHEMA can be changed this way, and every value is
checked (type and range) before it is used, so a broken or edited file can't do anything odd.
"""

import os
import re
import threading
import time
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
    "BLOCKED_SITES": ("list", r"[a-z0-9][a-z0-9.-]{1,59}\.[a-z]{2,}"),
}

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,60}$")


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
        if not isinstance(value, str) or not re.fullmatch(r"([^\W\d_](?:[^\W\d_]|[ .'\-]){0,59})?", value.strip()):
            raise ValueError(key)
        return value.strip()
    if kind == "label":
        if not isinstance(value, str) or len(value) > 200 or not value.isprintable():
            raise ValueError(key)
        return value
    if kind == "name":
        if not isinstance(value, str) or not _NAME.match(value):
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


def look_again(config, tell, wait=5, tries=60):
    """After the start: tell you when your settings could not be read, because then your blocked apps would open again."""
    for _ in range(tries):
        saved = load()
        if not store.locked(FILE):
            break
        time.sleep(wait)                 # a backup holds the file
    if saved:
        for key, value in saved.items():
            if getattr(config, key, None) == DEFAULTS.get(key) != value:           # not what you changed in the meantime
                setattr(config, key, value)
    elif store.locked(FILE) or any(copy.exists() and _newer(copy) for copy in store.copies(FILE)):
        tell("I couldn't read your settings, so I use the standard ones. Please look at your blocked apps and websites in Settings.")


def _newer(copy) -> bool:
    """Was this damaged copy put aside just now, and not weeks ago?"""
    try:
        return time.time() - copy.stat().st_mtime < 600
    except OSError:
        return False


def save(values: dict) -> dict:
    """Check and save settings (adds to what is already saved). Returns what was saved."""
    values = {key: clean(key, value) for key, value in values.items()}
    with _lock:                          # the Settings window and your voice can save at the same moment
        saved = {**load(), **values}
        store.write_json(FILE, saved)
    return saved


def reset():
    """Back to the standard settings, except what you blocked and whether your talks are saved."""
    with _lock:
        kept = {key: value for key, value in load().items() if key in KEPT}
        FILE.unlink(missing_ok=True)
        if kept:
            store.write_json(FILE, kept)


DEFAULTS = {}     # config.py's own values, kept so "Reset to defaults" can bring them back


def apply_to(namespace):
    """Copy the saved settings on top of config.py's defaults. `namespace` is config's globals()."""
    DEFAULTS.update({key: namespace[key] for key in SCHEMA if key in namespace})
    namespace.update(load())
