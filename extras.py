"""
extras.py - small handy things Turtle can do on its own, instantly and offline:
notes, sums, a focus timer, coin and dice, a joke, and a low-battery warning.
"""

import ast
import operator
import random
import re
import threading
import time
from decimal import Decimal

import config
import pc
import store

# ------------------------------------------------------------------ notes
MAX_NOTES = 100
LONGEST_NOTE = 2000        # letters; more than you can say in one go or send from the phone
_lock = threading.Lock()          # the laptop and the Telegram bot can save at the same moment


def _notes_file():
    return config.DATA_DIR / "notes.json"


def notes() -> list:
    return [n for n in store.read_json(_notes_file(), list) if isinstance(n, str)]


def add_note(text: str) -> str:
    text = " ".join(str(text).split())[:LONGEST_NOTE]
    if not text:
        return "What should the note say?"
    with _lock:
        saved = notes()
        if len(saved) >= MAX_NOTES:                    # never throw an old note away silently
            return f"Your notes are full: I keep {MAX_NOTES}. Delete some first, then tell me again."
        store.write_json(_notes_file(), saved + [text[:1].upper() + text[1:]])
    return "Noted."


def read_notes() -> str:
    saved = notes()
    if not saved:
        return "You have no notes."
    first = "Your notes: " if len(saved) <= 5 else f"You have {len(saved)} notes. The latest five: "
    return first + " ".join(n.rstrip(".") + "." for n in saved[-5:])


def delete_notes(last_only=False) -> str:
    with _lock:
        saved = notes()
        if not saved:
            return "You have no notes."
        if last_only:
            store.write_json(_notes_file(), saved[:-1])
            return "I deleted your last note."
        # Keep a copy, in case it was said by mistake.
        copy = _notes_file().with_name("notes_deleted.json")
        store.write_json(copy, (store.read_json(copy, list) + saved)[-500:])
        store.write_json(_notes_file(), [])
        return "All notes deleted."


# ------------------------------------------------------------------ sums
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg}
_WORDS = [(r"\bmultiplied by\b|\btimes\b|(?<=\d) ?x ?(?=\d)", "*"), (r"\bdivided by\b|\bover\b", "/"),
          (r"\bplus\b", "+"), (r"\bminus\b|\btake away\b", "-"),
          (r"\bto the power of\b", "**"), (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3")]


def _value(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 12 or abs(left) > 1e6):
            raise ValueError("too big")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_value(node.operand))
    raise ValueError("not a sum")


NUMBERS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                      "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
NUMBERS.update({w: (i + 2) * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())})
_SIZES = (("hundred", 100), ("thousand", 1000), ("million", 10 ** 6), ("billion", 10 ** 9))


def _big_numbers(t: str) -> str:
    """'2 hundred and 5' -> '205', 'a thousand' -> '1000', '1.5 million' -> '1500000'."""
    for word, size in _SIZES:
        t = re.sub(rf"\ban? (?={word}\b)", "1 ", t)
        t = re.sub(rf"(?<!\d )(?<!\d)\b(?={word}\b)", "1 ", t)                 # "hundred times two"

        def whole(m, size=size):
            more = int(m.group(3) or 0)
            total = float(m.group(1)) * size + (more if more < size else 0)
            return f"{total:.10g}" + ("" if more < size else m.group(2))
        t = re.sub(rf"\b(\d+(?:\.\d+)?) {word}\b( (?:and )?(\d+)\b(?![.%]))?", whole, t)
    return t


def digits(t: str) -> str:
    """'twenty five' -> '25', 'two hundred and five' -> '205' (small letters only)."""
    t = re.sub(r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[- ](one|two|three|four|five|six|seven|eight|nine)\b",
               lambda m: str(NUMBERS[m.group(1)] + NUMBERS[m.group(2)]), t)
    t = re.sub(r"\b(" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")\b", lambda m: str(NUMBERS[m.group(1)]), t)
    return _big_numbers(t)


def calculate(text: str):
    """'12 times 7' -> '84'. None if it isn't simple arithmetic. Never runs code."""
    t = re.sub(r"(?<![\d.,])[1-9]\d{0,2}(?:,\d{3})+(?![\d,])", lambda m: m.group().replace(",", ""), text.lower())       # "1,500"
    t = re.sub(r"(?<=\d),(?=\d)", ".", t).replace(",", "").replace("\u00d7", "*").replace("\u00f7", "/").replace("\u2212", "-")    # "3,5"
    t = re.sub(r"\b(\d+) and a half\b", r"\1.5", digits(t))
    t = re.sub(r"(\d+(?:\.\d+)?) ?(?:%|percent) of (\d+(?:\.\d+)?)", r"(\1/100*\2)", t)
    t = re.sub(r"\b(?:an? |1 )?(half|quarter) (?:of )?(\d+(?:\.\d+)?)", lambda m: f"({m[2]}/{2 if m[1] == 'half' else 4})", t)
    t = re.sub(r"\b(?:the )?square root of (\d+(?:\.\d+)?)", r"(\1**0.5)", t)
    for pattern, symbol in _WORDS:
        t = re.sub(pattern, symbol, t)
    if len(t) > 80 or t.strip() in ("9/11", "24/7") or not re.fullmatch(r"[\d\s.+\-*/()]+", t) or not re.search(r"\d[\s)]*(\*\*|[+\-*/])|/100\*", t):
        return None
    try:
        result = _value(ast.parse(t.strip(), mode="eval").body)
        if isinstance(result, complex):
            return None
        if abs(result) > 1e15:
            return "That number is too big to say."
        if result and abs(result) < 0.0001:
            return "That's almost zero." if abs(result) < 1e-9 else format(Decimal(f"{result:.3g}"), "f")
    except ZeroDivisionError:
        return "You can't divide by zero."
    except (SyntaxError, ValueError, OverflowError, RecursionError):
        return None
    result = round(result, 4)
    return str(int(result)) if result == int(result) else str(result)


# ------------------------------------------------------------------ fun
JOKES = ["Why did the programmer quit? Because they didn't get arrays.",
         "I would tell you a UDP joke, but you might not get it.",
         "Why do turtles never forget? Turtle recall.",
         "There are ten kinds of people: those who understand binary, and those who don't.",
         "Why was the computer cold? It left its Windows open.",
         "A SQL query walks into a bar, goes up to two tables, and asks: may I join you?"]


def fun(what: str) -> str:
    if what == "coin":
        return random.choice(["Heads.", "Tails."])
    if what == "dice":
        return f"You rolled a {random.randint(1, 6)}."
    return random.choice(JOKES)


# ------------------------------------------------------------------ battery watch
class BatteryWatch:
    """Says once when the battery gets low and you're not plugged in."""

    def __init__(self, level=20, every=60):
        self.level, self.every = level, every
        self.next_look = time.time() + 30
        self.warned = False

    def check(self):
        if time.time() < self.next_look:
            return None
        self.next_look = time.time() + self.every
        percent, plugged = pc.power()
        if percent is None:
            return None
        if plugged or percent > self.level + 5:
            self.warned = False
        elif percent <= self.level and not self.warned:
            self.warned = True
            return f"Your battery is at {percent} percent. Time to plug in."
        return None
