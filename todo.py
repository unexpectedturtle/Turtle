"""
todo.py - your to-do list: "add homework to my list", "what's left to do", "I finished the homework".

Saved in data/todo.json. The desktop widget (widgets.py) and your voice change the same list, from
two different threads, so every change happens under a lock.
"""

import difflib
import re
import threading
import time

import config
import store

MAX_TASKS = 100
_lock = threading.RLock()


def _file():
    return config.DATA_DIR / "todo.json"


def tasks() -> list:
    """Every task as {"text": ..., "done": True or False}, oldest first."""
    with _lock:
        return [{"text": t["text"], "done": t.get("done") is True,
                 **({"added": t["added"]} if isinstance(t.get("added"), (int, float)) else {})} for t in store.read_json(_file(), list)
                if isinstance(t, dict) and isinstance(t.get("text"), str) and t["text"].strip()]


def open_tasks() -> list:
    return [t["text"] for t in tasks() if not t["done"]]


def date_undated(when: float):
    with _lock:
        saved = tasks()
        if any("added" not in t for t in saved):
            store.write_json(_file(), [{"added": when, **t} for t in saved])


def _tidy(text) -> str:
    text = " ".join(str(text).split()).strip(" .,!?")[:200]
    return text[:1].upper() + text[1:]


def add(text) -> str:
    text = _tidy(text)
    if not text:
        return "What should I add to your list?"
    with _lock:
        saved = tasks()
        if any(t["text"].lower() == text.lower() and not t["done"] for t in saved):
            return f"{text} is already on your list."
        if len(saved) >= MAX_TASKS:                    # make room, but never by dropping something unfinished
            saved = [t for t in saved if not t["done"]]
        if len(saved) >= MAX_TASKS:
            return "Your list is full. Finish something first."
        store.write_json(_file(), saved + [{"text": text, "done": False, "added": time.time()}])
    return f"Added to your list: {text}."


def read() -> str:
    left = open_tasks()
    if not left:
        return "Your to-do list is empty. Nice." if not tasks() else "Everything on your list is done. Well done!"
    if len(left) == 1:
        return f"One thing left: {left[0]}."
    shown = left[:6]
    more = f" And {len(left) - 6} more." if len(left) > 6 else ""
    return f"You have {len(left)} things to do: " + ". ".join(shown) + "." + more


def _words(text) -> set:
    skip = {"the", "a", "an", "my", "to", "do", "for", "of", "and", "some", "task", "it"}
    return {w for w in re.findall(r"\w+", text.lower()) if w not in skip}


def find(spoken, done=False):
    """The task that was meant ("homework" -> "Do my maths homework"), or None."""
    said = _words(spoken)
    texts = [t["text"] for t in tasks() if t["done"] == done]
    if not said:
        return None
    for text in texts:
        if _words(text) == said:
            return text
    inside = [text for text in texts if said <= _words(text)]
    if inside:
        return min(inside, key=len)
    close = difflib.get_close_matches(str(spoken).lower(), [t.lower() for t in texts], n=1, cutoff=0.75)
    return next((t for t in texts if close and t.lower() == close[0]), None)


_NTH = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]
_NUMBERS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
_WHICH = (rf"(?:(?:the |my )?(?P<nth>{'|'.join(_NTH)}|last)(?: (?:one|task|thing|item|to[- ]?do))|(?:the |my )?(?:task|number|item|thing)s?(?: number)? (?P<number>\d{{1,3}}|{'|'.join(_NUMBERS)}))")


def which(spoken) -> tuple:
    """All the open tasks that were meant ("the first one", "task 2", "milk and bread", "everything except milk"), and the words that fit none."""
    left, said = open_tasks(), " ".join(str(spoken).split()).lower()
    m = re.fullmatch(_WHICH, said)
    if m:
        place = (_NUMBERS.index(m["number"]) if m["number"] in _NUMBERS else int(m["number"]) - 1) if m["number"] else len(left) - 1 if m["nth"] == "last" else _NTH.index(m["nth"])
        return ([left[place]], []) if 0 <= place < len(left) else ([], [spoken])
    m = re.fullmatch(r"(?:everything|all(?: of them| (?:the |my )?(?:tasks|things|items))?)(?: (?:except|but)(?: for)? (?P<keep>.+))?", said)
    if m:
        kept, unknown = which(m["keep"]) if m["keep"] else ([], [])
        kept += [t for t in left if m["keep"] and _words(m["keep"]) and _words(m["keep"]) <= _words(t)]      # there may be two with "milk"
        return ([], unknown) if unknown else ([t for t in left if t not in kept], [])
    task = find(spoken)
    parts = [p for p in re.split(r",? and |, ", str(spoken)) if p.strip()]
    if task and (len(parts) < 2 or _words(spoken) <= _words(task)) or len(parts) < 2:                    # "salt and pepper" may be one task
        return ([task], []) if task else ([], [spoken])
    found, unknown = [], []
    if re.match(r"(?:the |my )?(?:task|number|item|thing)s?\b", said):             # "task 1 and 2"
        parts = [f"task {p}" if re.fullmatch(rf"\d{{1,3}}|{'|'.join(_NUMBERS)}", p.lower()) else p for p in parts]
    if re.fullmatch(_WHICH, parts[-1].lower()):                                      # "the first and the last task"
        parts = [f"{p} task" if re.fullmatch(rf"(?:the |my )?(?:{'|'.join(_NTH)}|last)", p.lower()) else p for p in parts]
    for part in parts:
        tasks_of_it, missing = which(part)
        found += [t for t in tasks_of_it if t not in found]
        unknown += missing
    return found, unknown


def _missing(words) -> str:
    return f"I can't find {' or '.join(map(str, words))} on your list."


def set_done(text, done=True):
    """Tick (or untick) the task with exactly this text."""
    with _lock:
        saved = tasks()
        for task in saved:
            if task["text"] == text and task["done"] != done:
                task["done"] = done
                break
        store.write_json(_file(), saved)


def _only_that(task, spoken) -> str:
    """"Milk", when the task is "Buy milk and eggs": the task becomes two, so the eggs stay. Returns the one that was meant."""
    m = re.fullmatch(r"((?:buy|get|pick up|bring|pack) )(.+)", task, re.I)
    parts = [p for p in re.split(r",? and |, ?", m[2]) if p.strip()] if m else []
    said = _words(re.sub(r"^(?:buy|get|pick up|bring|pack) ", "", str(spoken).strip(), flags=re.I))
    meant = [p for p in parts if _words(p) == said]
    if len(parts) < 2 or len(meant) != 1:
        return task
    others = [p for p in parts if p != meant[0]]
    rest = m[1] + (", ".join(others[:-1]) + " and " if len(others) > 1 else "") + others[-1]
    with _lock:
        saved = tasks()
        place = next((i for i, t in enumerate(saved) if t["text"] == task and not t["done"]), None)
        if place is None:
            return task
        saved[place:place + 1] = [{**saved[place], "text": m[1] + meant[0]}, {**saved[place], "text": rest}]
        store.write_json(_file(), saved)
    return m[1] + meant[0]


def finish(spoken) -> str:
    found, unknown = which(spoken)
    if len(found) == 1:
        found = [_only_that(found[0], spoken)]
    if not found:
        return _missing(unknown) if unknown else "Your to-do list is empty."
    for task in found:
        set_done(task)
    left = len(open_tasks())
    many = f"{', '.join(found[:4])}{f' and {len(found) - 4} more' if len(found) > 4 else ''} are finished. "
    return "Well done! " + (many if len(found) > 1 else f"{found[0]} is finished. ") + ("That was the last one." if not left else f"{left} left.") + (f" {_missing(unknown)}" if unknown else "")


def remove(spoken, exactly=False) -> str:
    with _lock:
        found, unknown = ([spoken], []) if exactly else which(spoken)
        if len(found) > 1:
            saved = tasks()
            _keep_copy([t for t in saved if t["text"] in found and not t["done"]])
            store.write_json(_file(), [t for t in saved if t["done"] or t["text"] not in found])
            return f"I took this off your list: {', '.join(found[:6])}{f' and {len(found) - 6} more' if len(found) > 6 else ''}." + (f" {_missing(unknown)}" if unknown else "")
        task, done = (found[0] if exactly else _only_that(found[0], spoken)) if found else None, False
        if not task:
            task, done = find(spoken, done=True), True
        if not task:
            return f"I can't find {spoken} on your list."
        saved = tasks()
        del saved[next(i for i, t in enumerate(saved) if t["text"] == task and t["done"] == done)]       # last week's "buy milk" may be there too
        store.write_json(_file(), saved)
    return f"I took {task} off your list." + (f" {_missing(unknown)}" if unknown and not done else "")


def _keep_copy(saved):
    """In case it was said by mistake."""
    copy = _file().with_name("todo_deleted.json")
    store.try_write_json(copy, (store.read_json(copy, list) + saved)[-300:])


def clear(finished_only=False) -> str:
    with _lock:
        saved = tasks()
        if not finished_only and saved:
            _keep_copy(saved)
        store.write_json(_file(), [t for t in saved if finished_only and not t["done"]])
    return "I cleared the finished tasks." if finished_only else "Your to-do list is empty now."


def clear_shopping() -> str:
    """"Clear my shopping list": what you wanted to buy goes, your other tasks stay."""
    with _lock:
        saved = tasks()
        kept = [t for t in saved if not re.match(r"buy\b", t["text"], re.IGNORECASE)]            # "Get a haircut" is not shopping
        if len(kept) == len(saved):
            return "There's nothing to buy on your list."
        _keep_copy(saved)
        store.write_json(_file(), kept)
    gone = [re.sub(r"^buy ", "", t["text"], flags=re.IGNORECASE) for t in saved if t not in kept]
    return f"I took this off your list: {', '.join(gone[:6])}{f' and {len(gone) - 6} more' if len(gone) > 6 else ''}. Your other tasks are still there."


def changed():
    """Something that changes whenever the list is saved (so the widget knows when to redraw)."""
    try:
        now = _file().stat()
        return now.st_mtime_ns, now.st_size, now.st_ino              # two changes in one moment have the same time, but each save is a new file
    except OSError:
        return 0


# ------------------------------------------------------------------ understanding what you said
LIST = r"(?:(?:my|the|your) )?(?:(?:to[- ]?do|two do|task|shopping)s? )?(?:list(?: of (?:my )?(?:tasks|to[- ]?dos|things to do))?|to[- ]?dos?|tasks)"


def parse(raw: str):
    """A to-do request as an action, or None. `raw` keeps its capitals and commas."""
    low = re.sub(r"\s+", " ", raw.lower()).strip(" .!?")
    raw = re.sub(r"\s+", " ", raw).strip(" .!?")
    m = re.fullmatch(rf"(?:add|put|write)(?: down)? (.+?),? (?:to|on|in|into) ({LIST})", raw, re.IGNORECASE)
    if m and m.group(1).lower() in ("it", "that", "this", "them", "these", "those"):
        return None                                 # the AI knows what you were talking about
    if m:
        what = re.sub(r" back$", "", m.group(1)) if low.startswith("put") else m.group(1)
        if re.search(r" (?:to|on) (?:the|my) (?:[\w-]+ )?list and ", what, re.IGNORECASE):
            return None                             # "milk to the shopping list and eggs to the to-do list": two wishes
        if "shopping" in m.group(2).lower() and not re.match(r"(buy|get)\b", what, re.IGNORECASE):
            what = "Buy " + what
        return {"type": "todo", "do": "add", "text": what}
    m = re.fullmatch(r"(?:(?:add|make|create) )?(?:a )?(?:new )?(?:task|to[- ]?do)(?:\s*[:,]\s*| to | called )(.+)", raw, re.IGNORECASE) \
        or re.fullmatch(r"(?:add|(?:add|make|create) an?) (?:new )?(?:task|to[- ]?do) (?!(?:for|on|in|at|about|and|list|called|bar|manager)\b|to\b)(.+)", raw, re.IGNORECASE)
    if m:
        return {"type": "todo", "do": "add", "text": m.group(1)}
    if re.fullmatch(rf"(?:what(?:'s| is)(?: left)? on|read(?: me)?|tell me|check) {LIST}|what(?:'s| is) {LIST}|"
                    r"what(?:'s| is) left(?: to do)?|what (?:do i have|have i got|else do i have) (?:left )?to do(?: today)?|"
                    rf"how many (?:tasks|things|items|to[- ]?dos) (?:are there|are|do i (?:still )?have|have i got)(?: left| still)?(?: (?:on|in) {LIST}| to do| left)?(?: today)?|"
                    r"(?:what(?:'s| are) )?my (?:tasks|to[- ]?dos)|tasks|to[- ]?dos?|what should i do (?:today|next)", low):
        return {"type": "todo", "do": "read"}
    if re.fullmatch(rf"(?:show|open)(?: me)? {LIST}", low):
        return {"type": "todo", "do": "show"}
    if re.fullmatch(rf"(?:clear|delete|empty|remove)(?: all)?(?: of)? {LIST}|(?:clear|delete|remove|take) (?:everything|all(?: (?:the |my )?(?:tasks|things|items))?) (?:(?:from|on|off) |in (?=my |.*(?:do|task|shopping))){LIST}", low):
        if "shopping" in low:
            return {"type": "todo", "do": "clear_shopping"}
        return {"type": "todo", "do": "clear"}
    if re.fullmatch(rf"(?:clear|delete|remove)(?: all)?(?: the| my)? (?:finished|done|completed) (?:tasks|things|ones|to[- ]?dos)(?: from {LIST})?", low):
        return {"type": "todo", "do": "clear_finished"}
    m = re.fullmatch(rf"(?:remove|delete|take|cross|tick|check) (.+?) (?:off|from|off of) {LIST}", low)
    if m:
        return {"type": "todo", "do": "done" if low.startswith(("cross", "tick", "check")) else "remove", "text": m.group(1)}
    here = re.sub(rf" (?:on|in|from) {LIST}$", "", low)                 # "check off milk on my to-do list"
    m = re.fullmatch(r"(?:mark|tick|check|cross) (?:off )?(.+?)(?: off| as (?:done|finished|complete[d]?)| done)", here) \
        or re.fullmatch(r"(?:tick|check|cross) off (.+)", here)
    if m and re.search(r"\bnot$", m.group(1)):
        return None                                 # "mark bread as not done"
    if m:
        return {"type": "todo", "do": "done", "text": m.group(1)}
    m = re.fullmatch(rf"(?P<verb>delete|remove|finish|complete) (?P<which>{_WHICH})", low)
    if m and "task" in m["which"]:                  # "delete the first task"
        return {"type": "todo", "do": "remove" if m["verb"] in ("delete", "remove") else "done", "text": m["which"]}
    # "I finished the homework" only counts when the homework really is on the list.
    m = re.fullmatch(r"(?:i(?:'ve| have|'m| am)?(?: just)? )?(?:finished|completed|did|done)(?: with)? (.+)|(.+) is (?:done|finished)", low)
    if m and find(m.group(1) or m.group(2)):
        return {"type": "todo", "do": "done", "text": m.group(1) or m.group(2)}
    return None


def run(action) -> str:
    do, text = action.get("do"), str(action.get("text") or "")
    if do == "add":
        return add(text)
    if do == "done":
        return finish(text)
    if do == "remove":
        return remove(text)
    if do == "clear":
        return clear()
    if do == "clear_shopping":
        return clear_shopping()
    if do == "clear_finished":
        return clear(finished_only=True)
    return read()
