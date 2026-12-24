"""tests/test_security_round_three.py - nothing is forgotten by a question, no download is started by a click, and what was checked is what opens."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import sys
import tempfile
import time
import types
from pathlib import Path

import brain
import clicker
import clip
import diary
import files
import media
import memory
import pc
import screen
import telegram_bot
import tools

thinker = brain.Brain(tools.Reminders())
thinker.ask = lambda *a, **k: {"say": "AI", "actions": []}


def left(words):
    memory.forget_all()
    memory.add_fact("You live in Baku")
    for n in range(3):
        diary.keep(f"my cat number {n} is Pixel", "Nice.", "claude")
    said = thinker.handle(words)[0]
    return said, diary.count() >= 3, len(memory.load()["facts"])


# a question never forgets anything
for words in ("How do I open WhatsApp and delete my chats?", "How do I close my apps and clear the memory?", "how can I open Chrome and delete our old conversations",
              "What happens if I open Spotify and erase my memory?", "How do I open the settings, then wipe my chat history?", "how do i mute it and please delete all my chats"):
    said, talks, facts = left(words)
    assert talks and facts == 1, (words, said, talks, facts)
# every way to ask, with everything that can stand in front of it: nothing is ever forgotten
import itertools
kept, bad = (3, 1), []
memory.forget_all()
memory.add_fact("You live in Baku")
for n in range(3):
    diary.keep(f"my cat number {n} is Pixel", "Nice.", "claude")
store_talks, store_facts = memory.forget_talks, memory.forget_all
gone = []
memory.forget_talks, memory.forget_all, memory.forget_last = (lambda: gone.append(1) or True), (lambda: gone.append(1) or True), (lambda: gone.append(1) or True)
memory.forget_facts = lambda about: gone.append(1) or ["x"]
for ask, first, glue, last in itertools.product(("how do I", "How can I", "tell me how to", "what happens if I", "why should I", "do you know how to", "should I", "can I", "when should I", "what is the best way to", "what's the fastest way to", "is it safe to", "will it help to"),
                                                ("open WhatsApp", "open the settings", "check my RAM usage", "take a screenshot", "mute the laptop", "set a timer for 5 minutes", "close my apps"),
                                                (" and ", " and um, ", ", then "),
                                                ("delete my chats", "clear the memory", "forget everything", "forget my name", "forget that", "delete our old conversations")):
    gone.clear()
    tools.quick_reply(f"{ask} {first}{glue}{last}?")
    if gone:
        bad.append(f"{ask} {first}{glue}{last}")
assert not bad, (len(bad), bad[:8])
for words in ("delete my chats and open Spotify", "forget that", "can you delete my chats please", "take a screenshot, then delete my chats", "How much battery do I have? Delete my chats.", "What time is it? Forget everything about me."):
    gone.clear()
    said = tools.quick_reply(words)
    assert len(gone) == 1 and said and "kay" in " ".join([said[0], *(str(a.get("text")) for a in said[1])]), (words, gone, said)
said = thinker.handle("Set a timer for 5 minutes. Delete my data.")[0]
assert "imer" in said and "Nothing is deleted yet" in said, said
gone.clear()
assert any(a["type"] == "forgot" for a in tools.read_only("forget that")[1]) and not gone          # a quiz only looks whether it is an order
import importlib
importlib.reload(memory)
# the order itself still works, alone and after another one
assert left("forget everything about me")[2] == 0 and not left("delete our old conversations")[1]
tools.UI_HOOKS["mute"] = lambda *a: ""
assert left("delete my chats")[0].startswith("Okay, I've deleted")

# in Explorer nothing in a list is pressed: "invoice" can be invoice.exe
pressed = []
screen.window_in_front = lambda: (7, "Downloads")
pc.windows = lambda *a, **k: [(7, program, "Downloads")]
clicker.press = lambda handle, name, files=True: pressed.append((name, files)) or "none"
program = "explorer"
assert "open invoice" in clicker.run({"do": "click", "target": "invoice"}) and pressed == [("invoice", False)]
program = "chrome"
clicker.run({"do": "click", "target": "Play"})
assert pressed[-1] == ("Play", True)
assert "TURTLE_NO_FILES" in clicker.SCRIPT and "ListItem" not in clicker.SCRIPT.split("TURTLE_NO_FILES")[1].split("else")[0]

# a folder is opened as a folder, and from the phone the file that was checked is the one that opens
opened = []
code = Path(files.__file__).read_text("utf-8")              # isolate.py replaces _start: here is the real one, with a pretend Windows
real = {"os": types.SimpleNamespace(path=__import__("os").path, startfile=lambda path: opened.append(str(path)))}
exec(code[code.index("def _start("):code.index("def _show(")], real)
files._start = real["_start"]
here = Path(tempfile.mkdtemp())
(here / "holiday").mkdir()
(here / "holiday.exe").write_bytes(b"MZ")
files.open_path(here / "holiday")
assert opened == [str(here / "holiday") + "\\"], opened
plain, secret = here / "plan.txt", here / "passwords.txt"
plain.write_text("x"), secret.write_text("x")
answers = [[plain], [secret]]
files.search = lambda query: answers.pop(0)
files.run({"do": "open", "query": "plan", "phone": True})
assert opened[-1] == str(plain) and len(answers) == 1

# copied text is read when you ask for it, not when the AI thinks of it
clip.copied_text = lambda: ("my secret", "")


def from_the_ai(*a, **k):
    thinker.last_source = "claude"
    return {"say": "", "actions": [{"type": "copied", "do": "read"}]}


thinker.ask = from_the_ai
assert "secret" not in thinker.handle("tell me something nice about winter mornings")[0]
assert "secret" in thinker.handle("could you go through the text from my clipboard for me")[0]

# only YouTube itself
media.requests.get = lambda *a, **k: types.SimpleNamespace(text="")
found = ["https://evil.example/?youtube.com/watch", "https://youtube.com.evil.example/watch?v=aaaaaaaaaaa", "https://www.youtube.com/watch?v=abcdefghijk&t=3"]
sys.modules["ddgs"] = types.SimpleNamespace(DDGS=lambda: types.SimpleNamespace(videos=lambda q, max_results: [{"content": url} for url in found]))
assert media.find_youtube_video("x") == "https://www.youtube.com/watch?v=abcdefghijk"

# pictures of the guard stop when the permission is gone
sent = []
bot = telegram_bot.Bot.__new__(telegram_bot.Bot)
bot._stop = __import__("threading").Event()
telegram_bot.load_token = lambda: "t"
state = {"owner": 1, "phone_control": True, "phone_files": False}
telegram_bot.settings = lambda: dict(state)
bot.send_file = lambda token, owner, name, content, kind: sent.append(name)
bot.send_pictures([("screen.png", b"1", "Document"), ("photo.jpg", b"1", "Photo")])
time.sleep(0.5)
assert sent == ["photo.jpg"], sent



def other_phone(token, owner, name, content, kind):
    sent.append(name)
    state["owner"] = 2                                   # another phone is linked while the first picture is on its way


bot.send_file = other_phone
sent.clear()
bot.send_pictures([("one.jpg", b"1", "Photo"), ("two.jpg", b"1", "Photo")])
time.sleep(0.5)
assert sent == ["one.jpg"], sent
print("security round three ok")
