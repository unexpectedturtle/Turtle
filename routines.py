"""
routines.py - one sentence, several jobs: "work mode", "study mode", "relax mode".

To change them or add your own, create data/routines.json, for example:
    {"movie": [{"type": "open_website", "url": "https://www.youtube.com"},
               {"type": "laptop", "do": "volume", "value": 60}]}
Then say "movie mode". A routine can only open apps and websites, play music, show widgets and set
volume, brightness or the laptop mode. It can't close, delete or lock anything.
"""

import json
import re

import config

DEFAULTS = {
    "work": [{"type": "laptop", "do": "mode", "value": "balanced"},
             {"type": "laptop", "do": "volume", "value": 30},
             {"type": "open_app", "name": "notion"}],
    "study": [{"type": "laptop", "do": "mode", "value": "silent"},
              {"type": "laptop", "do": "volume", "value": 20},
              {"type": "open_app", "name": "notion"}],
    "relax": [{"type": "laptop", "do": "mode", "value": "balanced"},
              {"type": "play_music", "query": ""}],
}
ALLOWED = {"open_app", "open_website", "play_music", "widget", "laptop"}
LAPTOP = {"volume", "brightness", "mode"}


def load() -> dict:
    """The built-in routines plus yours, with anything not allowed thrown away."""
    routines = dict(DEFAULTS)
    try:
        mine = json.loads((config.DATA_DIR / "routines.json").read_text("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        mine = {}
    for name, steps in (mine.items() if isinstance(mine, dict) else []):
        if not re.fullmatch(r"[a-z]{2,20}", str(name)) or not isinstance(steps, list):
            continue
        good = [s for s in steps[:8] if isinstance(s, dict) and s.get("type") in ALLOWED
                and (s.get("type") != "laptop" or s.get("do") in LAPTOP)]
        if good:
            routines[name] = good
    return routines
