"""
memory.py - things Turtle remembers about you between conversations (and after restarts).

Say: "Hey Turtle, my name is Sam"            -> remembers your name
     "Hey Turtle, remember that I study IT"  -> remembers a fact
     "What's my name?" / "What do you remember about me?"
     "Forget everything about me"            -> clears it all
The AI can also save facts it learns while you talk.
Everything stays on your laptop in data/memory.json (not uploaded to GitHub).
"""

import json
import threading

import config

FILE = config.DATA_DIR / "memory.json"
MAX_FACTS = 50
_lock = threading.Lock()


def load() -> dict:
    try:
        data = json.loads(FILE.read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("name", "")
    data.setdefault("facts", [])
    return data


def _save(data):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), "utf-8")


def name() -> str:
    return load()["name"] or config.USER_NAME


def set_name(new_name: str):
    clean = " ".join(new_name.strip(" .!?,").split())[:40].title()
    if not clean:
        return ""
    with _lock:
        data = load()
        data["name"] = clean
        _save(data)
    return clean


def forget_name():
    with _lock:
        data = load()
        data["name"] = ""
        _save(data)


def add_fact(fact: str) -> bool:
    fact = " ".join(str(fact).split()).strip(" .")[:200]
    if len(fact) < 3:
        return False
    with _lock:
        data = load()
        if fact.lower() in (f.lower() for f in data["facts"]):
            return True
        data["facts"] = (data["facts"] + [fact])[-MAX_FACTS:]
        _save(data)
    return True


def forget_all():
    with _lock:
        _save({"name": "", "facts": []})


def describe() -> str:
    """For the AI's prompt: what Turtle knows about the user."""
    data = load()
    parts = []
    if data["name"] or config.USER_NAME:
        parts.append(f"The user's name is {data['name'] or config.USER_NAME}.")
    parts += data["facts"]
    return " ".join(p if p.endswith(".") else p + "." for p in parts) or "nothing yet"
