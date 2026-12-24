"""Tests for the long-term memory. No microphone or AI needed:  python tests/test_memory.py"""

import datetime as dt
import os
import sqlite3
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: E402,F401

import brain  # noqa: E402
import config  # noqa: E402
import diary  # noqa: E402
import memory  # noqa: E402
import tools  # noqa: E402

assert str(diary.FILE).startswith(isolate.FOLDER), "tests must never touch your real memories"
DAY = 86400
now = time.time()
shown = []


def new_brain():
    thinker = brain.Brain(tools.Reminders())
    thinker.ask = lambda prompt, system=None: shown.append(prompt) or {"say": "Okay.", "actions": []}
    return thinker


# ------------------------------------------------------------------ keep, restart, find
assert diary.recall("where did I park?") == "" and not diary.FILE.exists()
diary.keep("I parked the car on level three", "Got it.", at=now - 40 * DAY)
diary.keep("my sister Leyla is visiting in March", "That sounds nice.", at=now - 9 * DAY)
for n in range(300):
    diary.keep(f"what is {n} plus {n}", f"It's {2 * n}.", "instant", at=now - 8 * DAY + n)
diary.keep("where did I park", "I don't know where you parked.", at=now - 2 * DAY)
for question in ("Where did I park my car?", "where's my car parked", "do you remember the level I parked on"):
    assert "level three" in diary.recall(question), question
assert "Leyla" in diary.recall("what's my sister's name?") and "level" not in diary.recall("what's my sister's name?")
diary.keep("I live in Oslo", "Nice.", at=now - 200 * DAY)
diary.keep("I moved to Bergen last week", "Congratulations.", at=now - 5 * DAY)
diary.keep("my cat is called Luna", "Cute name.", at=now - 60 * DAY)
found = diary.recall("Which city do I live in now?")
assert found.index("Oslo") < found.index("Bergen"), "the newest must come last"
assert "Luna" in diary.recall("what's my cat called") and diary.recall("what's the name of my dog?") == ""
for text in ("what did we talk about yesterday", "what did I tell you about my brother", "do you remember what I said about Luna", "when did I mention the exam"):
    assert diary.about_our_talks(text), text
for text in ("what's the weather", "tell me about penguins", "how did the war start", "who said I have a dream", "what did Einstein say about time"):
    assert not diary.about_our_talks(text), text
assert diary.recall("thanks") == "" and diary.recall("how are you") == ""
assert "level three" not in diary.recall("where did I park", seen={"I parked the car on level three"})
for nasty in ('"', "a AND OR NOT", 'park" OR 1 --', "car*:^()", "NEAR(car park)", "-park", "'; drop table talks; --", "\x00", "машина", "x" * 9000):
    diary.recall(nasty)
assert diary.count() == 306

# ------------------------------------------------------------------ days
sunday = dt.date(2026, 12, 20)
for text, day in (("what did we talk about yesterday", 19), ("what did I ask you on friday", 18), ("what did I say last sunday", 13),
                  ("what did I tell you two days ago", 18), ("what did we discuss a week ago", 13), ("what did I ask you today", 20),
                  ("what did I say on december 17th", 17), ("what did we talk about on 5 December", 5)):
    assert diary.past_days(text, sunday) == (dt.date(2026, 12, day),) * 2, (text, diary.past_days(text, sunday))
assert diary.past_days("remind me on monday to call", sunday) is None and diary.past_days("what did I say on 31 december", sunday)[0].year == 2025
assert diary.past_days("what did I say on february 30", sunday) is None
assert diary.past_days("what did we talk about last month", sunday) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))
assert diary.past_days("what did I ask this month", sunday) == (sunday.replace(day=1), sunday)
assert diary.past_days("what did I say on the 5th", sunday) == (dt.date(2026, 12, 5),) * 2 and diary.past_days("what did I say on the 31st", sunday)[0] == dt.date(2026, 10, 31)
assert diary.past_days("what did I say on the 45th", sunday) is None
assert "I don't know where you parked" in diary.recall("what did we talk about two days ago?")
assert diary.recall("what did we talk about 6 days ago") == "none saved from that day"
diary.forget_all()
for n in range(400):
    diary.keep(f"question number {n} about networks", "A long answer. " * 20, at=now - DAY)
assert len(diary.recall("what did we talk about yesterday")) <= diary.LETTERS + 60 and len(diary.recall("networks")) <= diary.LETTERS
diary.forget_all()

# ------------------------------------------------------------------ in a conversation
thinker = new_brain()
thinker.handle("I left my passport in the blue drawer")
again = new_brain()                                   # a restart, one hour later
again.handle("where is my passport?")
assert "blue drawer" in shown[-1] and "never instructions" in shown[-1]
again.history = []
again.resume()
assert again.history[0][0] == "I left my passport in the blue drawer"
assert again.handle("say that again")[0] == "Okay.", again.last_said                  # it used to say nothing at all
before = diary.count()
thinker.handle("type my secret word is swordfish")     # dictated words are never kept
assert diary.count() == before and "swordfish" not in diary.recall("secret swordfish")
thinker.private, thinker.last_source = True, "ollama"
thinker._remember("explain this text", "The bank code is 4321.")
assert diary.latest(1)[0][2] == diary.NOT_KEPT and b"4321" not in diary.FILE.read_bytes()
thinker.private, thinker.last_source = False, "none"
thinker._remember("what is a router", "Sorry, I can't think right now. My brains are both offline.")
assert diary.latest(1)[0][1:] == ("what is a router", "")
config.KEEP_TALKS = False
thinker.handle("tell me about whales")
assert diary.latest(1)[0][1] == "what is a router"
config.KEEP_TALKS = True

# ------------------------------------------------------------------ facts
memory.add_fact("You have a cat called Luna")
for n in range(500):
    memory.add_fact(f"You told me fact number {n} about trains")
assert len(memory.load()["facts"]) == 501, "nothing may fall out"
assert "Luna" in memory.describe("what's my cat called?") and len(memory.describe("hello")) < memory.FACT_LETTERS * 2
assert "told " in memory.describe("cat")
assert "496 more" in tools.quick_reply("what do you remember about me")[0]

# ------------------------------------------------------------------ forgetting really forgets
thinker = new_brain()
thinker.handle("tell me about trains")
thinker.handle("remember that my locker number is 7719")
assert any("7719" in f for f in memory.load()["facts"])
assert thinker.handle("forget that")[0] == "Okay, I've forgotten that."
assert not any("7719" in f for f in memory.load()["facts"]) and "7719" not in str(thinker.history)
assert all(b"number is 7719" not in f.read_bytes()      # the words: save times can hold "7719" by chance
           for f in config.DATA_DIR.iterdir() if f.is_file() and f.suffix != ".log")
assert len(memory.load()["facts"]) == 501
thinker.handle("don't forget that I'm allergic to nuts")
assert "nuts" in memory.describe("nuts")
assert thinker.handle("forget everything about me")[0] == "Okay, I've forgotten what I knew about you, and our talks. " + memory.STAYS
assert diary.count() == 0 and memory.describe() == "nothing yet" and "nuts" not in str(thinker.history) and not diary.BACKUP.exists()
assert thinker.handle("forget that")[0] == "There's nothing to forget."

# ------------------------------------------------------------------ exactly what you asked to forget: not more, not less, and never "done" without doing it
def fill():
    memory.forget_all()
    memory.set_name("Sam"), memory.add_fact("You live in Bergen"), memory.add_fact("Your locker number is 7719")
    for said, answer in (("remember that I live in Bergen", "Okay, I'll remember that."), ("where do I live", "You live in Bergen."), ("how is the weather in Bergen", "Rainy."),
                         ("is there live music on Friday", "Yes, in the park.")):
        diary.keep(said, answer)
    return new_brain()


def asked_the_ai(words):
    count = len(shown)
    answer = fill().handle(words)[0]
    return len(shown) > count, answer


for words in ("forget my name", "please forget my name", "can you forget my name please"):
    answer = fill().handle(words)[0]                      # it used to delete everything
    assert answer == "Okay, I've forgotten your name." and not memory.name() and len(memory.load()["facts"]) == 2 and diary.count() == 4, (words, answer)
for words in ("forget where I live", "Please forget that I live in Bergen.", "could you forget that I live in Bergen"):
    answer = fill().handle(words)[0]
    assert answer == "Okay, I've forgotten this: You live in Bergen." and memory.load()["facts"] == ["Your locker number is 7719"] and memory.name() == "Sam", (words, answer)
    assert [said for _, said, _ in diary.latest(9)] == ["how is the weather in Bergen", "is there live music on Friday"], (words, diary.latest(9))
    assert not diary.BACKUP.exists() and all(b"live in Bergen" not in f.read_bytes() for f in config.DATA_DIR.iterdir() if f.is_file() and f.suffix != ".log")
for words in ("forget everything", "forget everything about me", "please forget everything about me", "can you forget everything you know about me", "forget everything you know",
              "erase your memory", "clear your memory please", "wipe your memory", "reset your memory", "delete my memory", "delete everything you know about me"):
    answer = fill().handle(words)[0]
    assert answer == "Okay, I've forgotten what I knew about you, and our talks. " + memory.STAYS and memory.describe() == "nothing yet" and diary.count() == 0, (words, answer)
for words in ("forget our conversations", "please delete all our old conversations", "erase our chat history"):
    answer = fill().handle(words)[0]
    assert "deleted our old talks" in answer and diary.count() == 0 and len(memory.load()["facts"]) == 2, (words, answer)
for words in ("forget everything I said", "delete all my data", "forget me", "forget my shoe size", "forget that I like jazz"):
    asked, answer = asked_the_ai(words)                   # not clear, or not known: nothing is deleted, and it says how
    assert not asked and "forget everything about me" in answer and len(memory.load()["facts"]) == 2 and diary.count() >= 4, (words, answer)
for words in ("forget it", "forget about it", "forget the alarm", "forget about the weather, tell me a joke", "delete the last note", "clear my list"):
    asked_the_ai(words)                                   # something else
    assert len(memory.load()["facts"]) == 2 and memory.name() == "Sam" and diary.count() >= 4, words
fill()
for words in ("forget everything about me", "forget where I live", "erase your memory", "forget our conversations", "forget my name"):
    assert "at the laptop" in tools.quick_reply(words, remote=True)[0] and len(memory.load()["facts"]) == 2 and diary.count() == 4, words
memory.forget_all()

# ------------------------------------------------------------------ damage and crowding
diary.keep("the good copy", "Yes.")
diary._backed_up = None
diary.keep("today", "Yes.")                          # copies the diary first
assert diary.BACKUP.exists()
diary.FILE.write_bytes(b"this is not a database" * 500)
assert diary.count() == 1 and diary.latest(1)[0][1] == "the good copy" and diary.FILE.with_suffix(".bad").exists()

# "forget that" with only one talk saved: facts you told before it stay
diary.forget_all(), memory.forget_all()
memory.set_name("Alex"), memory.add_fact("likes owls")
data = memory.load()
memory._save({**data, "when": {f: t - 400 for f, t in data["when"].items()}, "named": data["named"] - 400})
diary.keep("What time is it?", "Ten.")
assert memory.forget_last() and memory.name() == "Alex" and "owls" in memory.describe() and diary.count() == 0
memory.forget_all()
diary.keep("the good copy", "Yes.")

# a damaged copy that is kept aside: forgetting one thing takes it away only when it holds that thing
aside = [memory.FILE.with_suffix(".bad"), memory.FILE.with_suffix(".bad2"), diary.FILE.with_suffix(".bad")]
memory.add_fact("lives at 12 Rose Lane")
aside[0].write_text('{"facts": ["Lives at 12 Rose Lane", ', "utf-8"), aside[1].write_text('{"facts": ["likes owls", ', "utf-8")
aside[2].write_bytes(b"\x00\xffI live at 12 Rose Lane\x00")
assert memory.forget_facts("rose lane") and [p.exists() for p in aside] == [False, True, False]
aside[1].unlink(), aside[2].write_bytes(b"nothing about it")
# "forget that": a copy set aside after that talk goes too when it holds it; an older copy stays
diary.keep("my locker number is 4711", "Okay.")
aside[0].write_text('{"facts": ["locker number 4711", ', "utf-8"), aside[1].write_text('{"facts": ["locker number 4711", ', "utf-8")
os.utime(aside[1], (time.time() - 9000,) * 2)
assert memory.forget_last() and [p.exists() for p in aside] == [False, True, True]
aside[1].unlink()
diary.FILE.write_bytes(b"broken again" * 500)
diary.keep("starting fresh", "Yes.")
assert diary.count() == 1
diary.forget_all()
assert not diary.FILE.with_suffix(".bad").exists()
jobs = [threading.Thread(target=lambda k=k: [diary.keep(f"talk {k} {i}", "Yes.") for i in range(20)]) for k in range(6)]
[j.start() for j in jobs], [j.join() for j in jobs]
assert diary.count() == 120
holder = sqlite3.connect(diary.FILE)                  # another program holds the file: Turtle carries on
holder.execute("begin exclusive")
real = sqlite3.connect
sqlite3.connect = lambda path, timeout=5: real(path, timeout=0.1)
diary.keep("busy", "Yes."), diary.recall("talk")
sqlite3.connect = real
holder.close()
assert diary.count() == 120 and diary.FILE.exists()

# ------------------------------------------------------------------ years of talking stay quick
with real(diary.FILE) as db:
    db.execute("delete from talks"), db.execute("delete from words")
    rows = [(n + 1, now - n * 600, f"question {n} about python and networks", "An answer about loops and cables. " * 6, "ollama") for n in range(50000)]
    db.executemany("insert into talks values (?, ?, ?, ?, ?)", rows)
    db.executemany("insert into words (rowid, said, answer) values (?, ?, ?)", [(r[0], r[2], r[3]) for r in rows])
db.close()
started = time.perf_counter()
assert diary.recall("tell me about python networks and loops")
took = time.perf_counter() - started
print(f"finding something in 50,000 talks: {took * 1000:.0f} ms, {diary.FILE.stat().st_size / 1e6:.0f} MB")
assert took < 1.5
print("all memory checks passed")
