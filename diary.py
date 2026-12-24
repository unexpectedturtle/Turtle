"""
diary.py - Turtle's long-term memory: every conversation, kept on this laptop.

Each question and answer is saved in data/diary.db (SQLite, a small database that comes with Python).
When you ask something, Turtle looks for old talks with the same words and shows the best few to the AI:

    "I parked on level three"  ...days later...  "where did I park?"
    "What did we talk about yesterday?"

Words you dictated are never saved, and neither are answers about copied text or your screen.
"Forget that" removes the last talk, "forget everything about me" removes them all.
"""

import datetime as dt
import logging
import os
import re
import sqlite3
import threading
import time

import config

log = logging.getLogger("turtle.diary")

FILE = config.DATA_DIR / "diary.db"
BACKUP = config.DATA_DIR / "diary_backup.db"     # yesterday's copy, in case the file gets damaged
LETTERS = 1500                  # how much old talk is shown to the AI with one question
NOT_KEPT = "(about your copied text or screen: not kept)"
_lock = threading.Lock()
_backed_up = None

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]
# Words that say nothing about the subject.
EMPTY = set("""a about after again all also am an and any are as ask asked at be because been before but by call called can
    could did do does doing don't for from get give go going had has have he hello her hey him his how i i'd i'll
    i'm i've if in into is it it's its just know last let like me mention mentioned mine more my name named names no not now of ok okay on one or
    our out please put really remember said say she should so some something talk talked tell thanks that that's the
    their them then there these they thing things think this those time to today told too turtle up us was
    we were what what's when where where's which who who's why will with would yes yesterday you your""".split())
# Different words for the same thing: "where do I live?" also finds "I moved to Bergen".
SAME = [set(group.split()) for group in (
    "live lives living moved move city town home house flat apartment address", "job work works working company boss office",
    "study studies studying school university college course degree", "car vehicle parked park parking",
    "wife husband married partner girlfriend boyfriend", "mom mum mother", "dad father", "birthday born age",
    "doctor dentist appointment hospital", "trip travel travelling holiday vacation flight flying",
    "exam exams test tests", "buy bought purchase", "eat food dinner lunch restaurant", "film movie series", "ill sick illness")]
PAST = re.compile(r"\b(did|have|had|was|were|talked|said|told|asked|discussed|mentioned|remember)\b")
OUR_TALKS = re.compile(r"\b(?:what|when|where|who|which|how|did|do|have)\b.*\b(?:(?:did|have|had) (?:i|we)\b.*\b(?:say|said|tell|told|ask|asked|talk|"
                       r"talked|discuss|discussed|mention|mentioned|chat|chatted)|(?:i|we) (?:said|told|asked|talked|discussed|mentioned|chatted))\b")
NO_IDEA = re.compile(r"\b(don't|do not|didn't|haven't|can't) (know|remember|have|told|tell|find|recall|see)", re.I)


# ------------------------------------------------------------------ the file
def _open(path=None):
    path = path or FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    try:
        db.execute("pragma secure_delete = on")       # forgotten words are really wiped, not just hidden
        db.execute("create table if not exists talks (id integer primary key, at real, said text, answer text, kind text)")
        db.execute("create index if not exists talks_at on talks (at)")
        db.execute("create virtual table if not exists words using fts5 (said, answer, tokenize = 'porter unicode61')")
        return db
    except sqlite3.Error:
        db.close()
        raise


def _use(job, otherwise):
    """Run job(db). Memory trouble must never stop Turtle from answering."""
    with _lock:
        for _ in range(2):
            db = None
            try:
                db = _open()
                with db:
                    return job(db)
            except sqlite3.OperationalError as error:      # busy, disk full...: the file itself is fine
                log.warning("Diary: %s", error)
                return otherwise
            except sqlite3.DatabaseError as error:
                log.warning("The diary is damaged (%s): using the last good copy", error)
                if db:
                    db.close()
                    db = None
                if not _repair():
                    return otherwise
            except OSError as error:
                log.warning("Diary: %s", error)
                return otherwise
            finally:
                if db:
                    db.close()
    return otherwise


def _repair() -> bool:
    try:
        os.replace(FILE, FILE.with_suffix(".bad"))
        if BACKUP.exists():
            os.replace(BACKUP, FILE)
        return True
    except OSError:
        return False


def _back_up(db):
    """Once a day, before the first new talk, keep a copy."""
    global _backed_up
    today = dt.date.today()
    if _backed_up == today:
        return
    _backed_up = today
    if BACKUP.exists() and dt.date.fromtimestamp(BACKUP.stat().st_mtime) == today:
        return
    if db.execute("pragma quick_check").fetchone()[0] != "ok":
        return                                           # never replace a good copy with a damaged one
    copy = sqlite3.connect(BACKUP)
    try:
        db.backup(copy)
    finally:
        copy.close()


def today() -> tuple:
    """(how many things you asked today, the last one) for the dashboard."""
    start = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()

    def job(db):
        count = db.execute("select count(*) from talks where at >= ?", (start,)).fetchone()[0]
        row = db.execute("select said from talks where at >= ? order by at desc limit 1", (start,)).fetchone()
        return count, row[0] if row else ""
    return _use(job, (0, ""))


# ------------------------------------------------------------------ saving and forgetting
def keep(said: str, answer: str, kind="", at=None):
    if not config.KEEP_TALKS or not said.strip():
        return
    said, answer = said.strip()[:2000], answer.strip()[:2000]

    def job(db):
        try:
            _back_up(db)
        except (OSError, sqlite3.OperationalError) as error:
            log.warning("No copy of the diary today: %s", error)
        row = db.execute("insert into talks (at, said, answer, kind) values (?, ?, ?, ?)",
                         (at or time.time(), said, answer, kind)).lastrowid
        db.execute("insert into words (rowid, said, answer) values (?, ?, ?)", (row, said, answer))
    _use(job, None)


def forget_last() -> bool:
    """Remove the newest talk."""
    def job(db):
        row = db.execute("select max(id) from talks").fetchone()[0]
        if row is None:
            return False
        db.execute("delete from talks where id = ?", (row,))
        db.execute("delete from words where rowid = ?", (row,))
        db.execute("insert into words (words) values ('optimize')")     # really remove it from the word list too
        return True
    gone = _use(job, False)
    if gone:
        _remove(BACKUP)              # the copy may still hold it; a new one is made tomorrow
    return gone


def forget_about(fact: str, told=0.0) -> int:
    """Remove the talk in which this fact was told, and all that repeat it. How many there were."""
    words = subject_words(fact)

    def job(db):
        found = db.execute("select id, said, answer from talks where at >= ? and at < ? order by at limit 1", (told - 1, told + 60)).fetchall() if told else []
        rows = {row for row, said, answer in found if matches(words, f"{said} {answer}")}
        if len(words) > 1:                                      # one word alone ("smoke") would take talks about other things too
            query = " AND ".join('"' + w.replace('"', "") + '"' for w in words)
            rows |= {row for row, said, answer in db.execute("select t.id, t.said, t.answer from words join talks t on t.id = words.rowid where words match ?", (query,))
                     if matches(words, f"{said} {answer}") == len(words)}
        for row in rows:
            db.execute("delete from talks where id = ?", (row,))
            db.execute("delete from words where rowid = ?", (row,))
        if rows:
            db.execute("insert into words (words) values ('optimize')")
        return len(rows)
    gone = _use(job, 0) if FILE.exists() else 0
    if gone:
        _remove(BACKUP)              # the copy still holds them; a new one is made tomorrow
    return gone


def _remove(path) -> bool:
    try:
        path.unlink(missing_ok=True)
        return True
    except OSError as error:
        log.warning("Couldn't delete %s: %s", path.name, error)
        return False


def remove_if_it_holds(path, words):
    """Delete a damaged copy that has all these words in it."""
    try:
        text = path.read_bytes().decode("utf-8", "ignore") if path.exists() else ""
    except OSError as error:
        log.warning("Couldn't look in %s: %s", path.name, error)
        return
    if text and matches(words, text) == len(words):
        _remove(path)


def forget_all() -> bool:
    with _lock:
        return all([_remove(p) for p in (FILE, BACKUP, FILE.with_suffix(".bad"), FILE.with_name(FILE.name + "-journal"))])


def count() -> int:
    return _use(lambda db: db.execute("select count(*) from talks").fetchone()[0], 0) if FILE.exists() else 0


def latest(number: int) -> list:
    """The newest talks, oldest first: [(when, said, answer)]."""
    if not FILE.exists():
        return []
    rows = _use(lambda db: db.execute("select at, said, answer from talks order by id desc limit ?", (number,)).fetchall(), [])
    return rows[::-1]


# ------------------------------------------------------------------ finding
def subject_words(text: str) -> list:
    words = re.findall(r"[^\W_]+(?:'[^\W_]+)?", text.lower().replace("\u2019", "'"))
    words = [w[:-2] if w.endswith("'s") else w for w in words if w not in EMPTY]
    return list(dict.fromkeys(w for w in words if w not in EMPTY and (len(w) > 1 or w.isdigit())))[:12]


def matches(words, text) -> int:
    """How many of the words are in the text ("parking" also finds "parked")."""
    found = re.findall(r"[^\W_]+", text.lower())
    return sum(any(f == w or (len(w) > 3 and f.startswith(w[:max(4, len(w) - 3)])) for f in found) for w in words)


def about_our_talks(text: str) -> bool:
    """Is this a question about what was said before? Then the web can't know the answer."""
    return bool(OUR_TALKS.search(text.lower().replace("\u2019", "'")))


def past_days(text: str, today=None):
    """'what did I say yesterday' -> (first day, last day), or None if no past day is named."""
    today, t = today or dt.date.today(), text.lower()
    if not PAST.search(t):
        return None
    back = None
    numbers = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
    m = re.search(r"\b(\d{1,3}|a|one|two|three|four|five|six|seven) (day|week)s? ago\b", t)
    if "day before yesterday" in t:
        back = 2
    elif re.search(r"\b(yesterday|last night)\b", t):
        back = 1
    elif m:
        back = (int(m.group(1)) if m.group(1).isdigit() else numbers[m.group(1)]) * (7 if m.group(2) == "week" else 1)
    elif re.search(r"\b(today|this morning|this afternoon|earlier)\b", t):
        back = 0
    if back is not None:
        day = today - dt.timedelta(days=back)
        return day, day
    if re.search(r"\b(last|this|past) week\b", t):
        return today - dt.timedelta(days=7), today
    if re.search(r"\bthis month\b", t):
        return today.replace(day=1), today
    if re.search(r"\b(last|past) month\b", t):
        end = today.replace(day=1) - dt.timedelta(days=1)
        return end.replace(day=1), end
    m = re.search(rf"\b(?:on|last) ({'|'.join(DAYS)})\b", t)
    if m:
        day = today - dt.timedelta(days=(today.weekday() - DAYS.index(m.group(1)) - 1) % 7 + 1)
        return day, day
    month = "|".join(MONTHS)
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({month})\b", t)
    number, name = (m.group(1), m.group(2)) if m else (None, None)
    if not m:
        m = re.search(rf"\b({month}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b", t)
        number, name = (m.group(2), m.group(1)) if m else (None, None)
    if number:
        try:
            day = dt.date(today.year, MONTHS.index(name) + 1, int(number))
            day = day if day <= today else day.replace(year=today.year - 1)
            return day, day
        except ValueError:
            pass
    m = re.search(r"\bon the (\d{1,2})(?:st|nd|rd|th)\b", t)          # the last day with that number
    if m and 1 <= int(m.group(1)) <= 31:
        day = today
        while day.day != int(m.group(1)):
            day -= dt.timedelta(days=1)
        return day, day
    return None


def _on_days(first, last) -> list:
    start = dt.datetime.combine(first, dt.time()).timestamp()
    end = dt.datetime.combine(last + dt.timedelta(days=1), dt.time()).timestamp()
    return _use(lambda db: db.execute("select at, said, answer, kind from talks where at >= ? and at < ? order by at",
                                      (start, end)).fetchall(), [])


def _about(words) -> list:
    """Old talks with these words, the best first."""
    more = set().union(*[group for group in SAME if group & set(words)]) - set(words)
    query = " OR ".join('"' + w.replace('"', "") + '"' for w in [*words, *sorted(more)])     # quoted: never search commands
    rows = _use(lambda db: db.execute(
        "select t.at, t.said, t.answer, t.kind from words join talks t on t.id = words.rowid "
        "where words match ? order by bm25(words, 2.0, 1.0) limit 60", (query,)).fetchall(), [])
    best, seen = [], set()
    for place, (at, said, answer, kind) in enumerate(rows):
        hits = sum(1 if matches([w], said + " " + answer) else
                   0.5 if any(w in group and matches(group, said) for group in SAME) else 0 for w in words)
        if said.lower() in seen or hits < max(0.5, len(words) // 2):
            continue
        seen.add(said.lower())
        useless = bool(NO_IDEA.search(answer))             # "I don't know" doesn't help next time
        best.append((useless, -hits, place, (at, said, answer, kind)))
    return [row for *_, row in sorted(best, key=lambda b: b[:3])]


def _line(at, said, answer, room=170) -> str:
    when = dt.datetime.fromtimestamp(at).strftime("%a %d %b %Y, %H:%M")
    return f"- {when}. User: {said[:room]} | {config.NAME}: {answer[:room]}"


def recall(text: str, seen=()) -> str:
    """The old talks that can help with this question, for the AI's prompt ('' if there are none)."""
    if not config.KEEP_TALKS or not FILE.exists():       # switched off: the old talks are not used either
        return ""
    text = text.replace("\u2019", "'")
    days, words = past_days(text), None
    if days:
        words = [w for w in subject_words(text) if w not in DAYS + MONTHS + ["week", "days", "day", "ago", "night", "morning", "discuss", "discussed"]]
        rows = [r for r in _on_days(*days) if r[1] not in seen]
        rows = [r for r in rows if matches(words, r[1] + " " + r[2])] or rows
        rows = [r for r in rows if r[3] != "instant"] or rows      # real talks before "what time is it"
        if not rows:
            return "none saved from that day"
        lines = [_line(*r[:3], room=90) for r in rows]
        most = max(1, LETTERS // (sum(map(len, lines)) // len(lines) + 1))
        if len(lines) > most:                              # a long day: a few from every part of it
            lines = [lines[i * len(lines) // most] for i in range(most)]
        return "\n".join(lines)
    words = subject_words(text)
    if not words:
        return ""
    lines, room = [], LETTERS
    for at, said, answer, _ in [r for r in _about(words) if r[1] not in seen][:5]:
        line = _line(at, said, answer)
        room -= len(line)
        if room < 0:
            break
        lines.append((at, line))
    return "\n".join(line for _, line in sorted(lines))     # oldest first, so the newest has the last word
