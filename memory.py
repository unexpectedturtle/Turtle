"""
memory.py - things Turtle remembers about you between conversations (and after restarts).

Say: "Hey Turtle, my name is Sam"            -> remembers your name
     "Hey Turtle, remember that I study IT"  -> remembers a fact
     "What's my name?" / "What do you remember about me?"
     "Forget that"                           -> forgets the last thing you talked about
     "Forget everything about me"            -> clears it all, the old conversations too
The AI can also save facts it learns while you talk. Whole conversations are kept by diary.py.
Everything is saved on your laptop in data/memory.json (not uploaded to GitHub).
"""

import datetime as dt
import threading
import time

import config
import diary
import habits
import missed
import store

FILE = config.DATA_DIR / "memory.json"
MAX_FACTS = 2000
FACT_LETTERS = 1200              # how many letters of facts are shown to the AI with one question
wiped = 0                        # goes up when you say "forget": the current conversation is dropped too
_lock = threading.Lock()


def load() -> dict:
    data = store.read_json(FILE, dict)
    name, facts = data.get("name"), data.get("facts")
    data["name"] = name if isinstance(name, str) else ""
    data["facts"] = [f for f in facts if isinstance(f, str)] if isinstance(facts, list) else []
    when = data.get("when")                       # when each fact was saved
    data["when"] = {f: t for f, t in when.items() if isinstance(t, (int, float))} if isinstance(when, dict) else {}
    data["named"] = data["named"] if isinstance(data.get("named"), (int, float)) else 0     # when you said your name
    return data


def _save(data):
    store.write_json(FILE, data)


def name() -> str:
    return load()["name"] or config.USER_NAME


def set_name(new_name: str):
    clean = " ".join(new_name.strip(" .!?,").split())[:40].title()
    if not clean:
        return ""
    with _lock:
        data = load()
        data["name"], data["named"] = clean, time.time()
        _save(data)
    return clean


def forget_name():
    with _lock:
        data = load()
        data["name"] = ""
        _save(data)


FULL = "My memory is full, so I couldn't keep that. Tell me something to forget first."


def full() -> bool:
    return len(load()["facts"]) >= MAX_FACTS


def add_fact(fact: str) -> bool:
    fact = " ".join(str(fact).split()).strip(" .")[:200]
    if len(fact) < 3:
        return False
    with _lock:
        data = load()
        if fact.lower() in (f.lower() for f in data["facts"]):
            return True
        if len(data["facts"]) >= MAX_FACTS:              # never drop an old one silently
            return False
        data["facts"] = data["facts"] + [fact]
        data["when"] = {f: t for f, t in data["when"].items() if f in data["facts"]}
        data["when"][fact] = time.time()
        _save(data)
    return True


STAYS = "Your notes, tasks, calendar, reminders, voice recordings and the log with your phone's messages stay until you delete them."


def forget_all() -> bool:
    global wiped
    with _lock:
        steps = [_forget_file] + [lambda copy=copy: copy.unlink(missing_ok=True) for copy in store.copies(FILE)]
        wiped += 1
    steps += [(config.DATA_DIR / name).unlink for name in ("notes_deleted.json", "todo_deleted.json") if (config.DATA_DIR / name).exists()]      # what you deleted, kept in case of a mistake
    done = True
    for step in (*steps, missed.clear, habits.clear):    # one file in use must not keep the others from being forgotten
        try:
            step()
        except OSError:
            done = False
    return diary.forget_all() and done


def _forget_file():
    if not store.try_write_json(FILE, {"name": "", "facts": []}):
        FILE.unlink(missing_ok=True)                     # a full disk: there is always room to delete


def forget_talks() -> bool:
    """Only the old conversations."""
    global wiped
    wiped += 1
    return diary.forget_all()


def forget_facts(about: str) -> list:
    """Forget the facts with these words, and the talks that told or repeated them. Returns the facts."""
    global wiped
    words = diary.subject_words(about)
    with _lock:
        data = load()
        gone = [f for f in data["facts"] if words and diary.matches(words, f) == len(words)]
        if gone:
            _save({**data, "facts": [f for f in data["facts"] if f not in gone], "when": {f: t for f, t in data["when"].items() if f not in gone}})
            wiped += 1
    for fact in gone:
        diary.forget_about(fact, data["when"].get(fact, 0))
        for copy in (*store.copies(FILE), diary.FILE.with_suffix(".bad")):       # a damaged copy, kept aside, may hold it too
            diary.remove_if_it_holds(copy, words)
    return gone


def forget_last() -> bool:
    """Forget the last talk, and any fact that was saved because of it."""
    global wiped
    now = time.time()
    recent = now - config.FORGET_AFTER_MINUTES * 60          # "that" is something from just now, not from last week
    talks = diary.latest(2) if config.KEEP_TALKS else []
    if talks and talks[-1][0] >= recent:
        at = talks[-1][0]
        before = max(talks[0][0] if len(talks) > 1 else 0, at - 180)          # only what came with this talk, also when it is the only one
    else:
        data = load()
        times = [t for t in [*data["when"].values(), data["named"]] if t >= recent]
        if not times:
            return False
        before, at, talks = max(times) - 0.001, now, []
    with _lock:
        data = load()
        if before < data["named"] <= at + 1:
            data["name"], data["named"] = "", 0
        gone = [f for f in data["facts"] if before < data["when"].get(f, 0) <= at + 1]
        data["facts"] = [f for f in data["facts"] if f not in gone]
        data["when"] = {f: t for f, t in data["when"].items() if f in data["facts"]}
        _save(data)                                      # first: if this file is in use, nothing is forgotten by halves
        wiped += 1
    done = diary.forget_last() if talks else True
    for copy in (*store.copies(FILE), diary.FILE.with_suffix(".bad")):           # a file damaged and set aside after this talk may hold it too
        try:
            newer = copy.stat().st_mtime >= at - 1
        except OSError:
            continue
        for words in map(diary.subject_words, [*gone, *([talks[-1][1]] if talks else [])]):
            if newer and words:
                diary.remove_if_it_holds(copy, words)
    return done


def _dated(fact, when) -> str:
    try:
        return f"{fact} (told {dt.date.fromtimestamp(when[fact]).strftime('%d %b %Y')})"
    except (KeyError, OverflowError, OSError, ValueError):
        return fact


def describe(about="") -> str:
    """For the AI's prompt: what Turtle knows about the user. With many facts, the ones that fit the question."""
    data = load()
    facts = data["facts"]
    if sum(map(len, facts)) > FACT_LETTERS:
        words = diary.subject_words(about)
        newest = range(len(facts) - 1, -1, -1)
        order = sorted(newest, key=lambda i: -diary.matches(words, facts[i])) if words else newest
        chosen, room = [], FACT_LETTERS
        for i in order:
            room -= len(facts[i])
            if room < 0:
                break
            chosen.append(i)
        facts = [facts[i] for i in sorted(chosen)]
    parts = []
    if data["name"] or config.USER_NAME:
        parts.append(f"The user's name is {data['name'] or config.USER_NAME}.")
    parts += [_dated(f, data["when"]) for f in facts]
    return " ".join(p if p.endswith(".") else p + "." for p in parts) or "nothing yet"
