"""Sentences that once did the wrong thing, plus reminders. Run: python tests/test_commands.py"""

import ctypes
import datetime as dt
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: F401,E402  (must come before any Turtle module)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import config  # noqa: E402
import memory  # noqa: E402
import tools  # noqa: E402


def action(sentence):
    reply = tools.quick_reply(sentence)
    return reply[1][0] if reply and reply[1] else {}


for sentence in ("is my computer silent", "open the game settings", "what is game mode", "put on some quiet music",
                 "what percentage of the earth is water", "show me the stats of messi"):
    got = action(sentence)
    assert got.get("do") != "mode" and got.get("type") != "dashboard", (sentence, got)
for sentence in ("game mode", "switch to silent mode", "turn on game mode", "set the laptop to performance",
                 "go silent", "can you turn on turbo mode"):
    assert action(sentence).get("do") == "mode", sentence
for sentence in ("show me my laptop usage", "show usage", "cpu usage", "how much ram", "open the dashboard"):
    assert action(sentence).get("type") == "dashboard", sentence

for sentence in ("can you call me later", "call me back", "can you call me a taxi"):
    tools.quick_reply(sentence)
    assert not memory.name(), (sentence, memory.name())
tools.quick_reply("now call me boss")
assert memory.name() == "Boss"

reminders = tools.Reminders(config.DATA_DIR / "reminders.json")
tomorrow = action("remind me to call mom tomorrow at 9 am")
assert tomorrow["day"] == "tomorrow" and tomorrow["text"] == "call mom", tomorrow
tools.run_actions([tomorrow], reminders)
assert dt.date.fromtimestamp(reminders.items[0]["due"]) == dt.date.today() + dt.timedelta(days=1)

daily = action("wake me up every day at 7")
assert daily["repeat"] == "daily", daily
tools.run_actions([daily], reminders)
alarm = next(r for r in reminders.items if r.get("repeat"))
alarm["due"] = time.time() - 1
assert reminders.pop_due() and any(r.get("repeat") and r["due"] > time.time() for r in reminders.items)

assert action("tonight remind me at 9 to read")["at"] == "9 pm"
assert action("what are my reminders")["do"] == "list"
tools.run_actions([action("cancel my alarm")], reminders)
assert [r["text"] for r in reminders.items] == ["call mom"], reminders.items
reminders.add("stretch", minutes=5)
said = tools.run_actions([action("cancel my reminder")], reminders)[0][0]
assert said.startswith("There are 2") and len(reminders.items) == 2, said
tools.run_actions([action("cancel the stretch reminder")], reminders)
assert [r["text"] for r in reminders.items] == ["call mom"], reminders.items
tools.run_actions([action("cancel all reminders")], reminders)
assert not reminders.items
for heard, meant in (("Open motion.", "Open notion."), ("make me a motion widget", "make me a notion widget"),
                     ("show me the motion page", "show me the notion page"),
                     ("explain the laws of motion", "explain the laws of motion")):
    assert tools.fix_misheard(heard) == meant, (heard, tools.fix_misheard(heard))
assert action("make me a motion widget")["kind"] == "notion"
for sentence in ("can you play chess with me", "what is the volume of a sphere with radius 3",
                 "i love the sound of 90s music", "the screen time of kids is up", "my friend is in silent mode",
                 "what does it mean to go away", "i don't want to go to sleep yet"):
    got = tools.quick_reply(sentence)
    assert got is None or not got[1], (sentence, got)
for sentence, value in (("volume 40", 40), ("set the volume to 70 percent", 70), ("volume to half", 50)):
    assert action(sentence).get("value") == value, sentence
for sentence in ("brightness 70", "make the screen brighter", "dim the screen"):
    assert action(sentence).get("do", "").startswith("brightness"), sentence
for sentence in ("go to sleep", "shut up", "i'm not talking to you"):
    assert action(sentence).get("type") == "sleep", sentence
assert action("wake me up at half past seven")["at"] == "7:30"
assert action("wake me up at quarter to 8")["at"] == "7:45"
assert action("set an alarm for 7 30")["at"] == "7:30"
assert action("set alarm 6am")["at"] == "6 am"
assert action("set a timer for one minute and 30 seconds")["minutes"] == 1.5
assert action("remind me in 2 and a half hours to eat")["minutes"] == 150
for sentence, weekday in (("remind me to submit homework on friday at 5 pm", 4),
                          ("remind me next monday at 9 to call dad", 0)):
    reminders.clear()
    tools.run_actions([action(sentence)], reminders)
    due = dt.datetime.fromtimestamp(reminders.items[0]["due"])
    assert due.weekday() == weekday and due > dt.datetime.now(), (sentence, due)
    assert reminders.items[0]["text"] in ("submit homework", "call dad"), reminders.items
import pc  # noqa: E402

for sentence, do in (("how much battery do i have", "battery"), ("what's my battery", "battery"),
                     ("can you lock my laptop", "lock"), ("take a screenshot", "screenshot")):
    assert action(sentence).get("do") == do, sentence
for sentence in ("is the battery dying fast these days", "how do i lock my laptop", "why take a screenshot"):
    got = action(sentence)
    assert got.get("do") not in ("battery", "lock", "screenshot"), (sentence, got)
assert action("close chrome") == {"type": "close_app", "name": "chrome"}
assert action("hide the mascot") == {"type": "mascot", "show": False}
fake = [(1, "chrome", "News - Google Chrome"), (2, "explorer", "Downloads"), (3, "pythonw", "Turtle"),
        (4, "notepad", "notes.txt - Notepad"), (5, "applicationframehost", "Calculator")]
assert pc.matching("chrome", fake) == [1] and pc.matching("notepad", fake) == [4] and pc.matching("calculator", fake) == [5]
for protected in ("explorer", "python", "turtle", "downloads"):
    assert pc.matching(protected, fake) == [], protected
assert pc.battery().startswith(("Your battery", "I can't"))
import briefing  # noqa: E402
import routines  # noqa: E402
import settings  # noqa: E402

assert action("work mode") == {"type": "routine", "name": "work"} and action("game mode")["do"] == "mode"
(config.DATA_DIR / "routines.json").write_text(
    '{"movie": [{"type": "laptop", "do": "lock"}, {"type": "clear_reminders"}, {"type": "close_app", "name": "x"},'
    ' {"type": "laptop", "do": "volume", "value": 60}], "bad name!": []}', "utf-8")
assert routines.load()["movie"] == [{"type": "laptop", "do": "volume", "value": 60}]
assert action("start movie mode")["name"] == "movie"
assert action("good morning")["type"] == "briefing" and action("brief me")["type"] == "briefing"
assert tools.quick_reply("what's the weather today") is None          # no city yet: the AI handles it
tools.run_actions([action("my city is london")], reminders)
assert config.WEATHER_CITY == "London" and settings.load()["WEATHER_CITY"] == "London"
assert action("what's the weather today")["type"] == "weather"
for bad in ("x; rm", "http://evil", "a" * 80):
    try:
        settings.clean("WEATHER_CITY", bad)
        raise AssertionError(bad)
    except ValueError:
        pass
briefing.weather = lambda: "Sunny."
reminders.clear()
assert "no reminders today. Sunny." in briefing.text(reminders)

import main  # noqa: E402


class Fake:
    """Stands in for the microphone, wake word, voice and window."""
    stopped, frames = False, 3
    def clear(self): pass
    def reset(self): pass
    def read(self, timeout=0):
        self.frames -= 1
        return "frame" if self.frames >= 0 else None
    def process(self, frame): return True
    def stop(self): self.stopped = True
    def speak(self, text, on_level=None): on_level(0.5)
    closed = False
    def ring(self, on_level=None): self.speak("", on_level=on_level)
    def emit(self, *a): pass
    def __getattr__(self, name): return self


for city in ("New York", "Saint-\u00c9tienne", "St. John's"):
    assert settings.clean("WEATHER_CITY", city) == city
assert action("my city is new york")["name"] == "New York"
assert tools.quick_reply("i live in fear") is None
for hostile in ({"type": "close_app", "name": "explorer"}, {"type": "city", "name": "x; format c"},
                {"type": "routine", "name": "no-such-routine"}):
    said = tools.run_actions([hostile], reminders)[0][0]
    assert said.startswith(("I don't", "Sorry")), (hostile, said)
assert config.WEATHER_CITY == "London"


class NotYou(Fake):
    """The detector fires, but speech recognition hears no "Turtle"."""
    spoken = 0
    def wake_phrase(self, audio, hint): return "i total"
    def speak(self, text, on_level=None):
        self.spoken += 1
        self.frames = 3
        on_level(0.5)


class Yes(Fake):
    def wake_phrase(self, audio, hint): return "hey turtle"


import numpy as np  # noqa: E402
import voice  # noqa: E402

voice.play_chime = lambda kind="wake": None
config.VERIFY_WAKE_WORD = True


def pretend(kind):
    """An assistant whose microphone, detector, voice and ears are all the fake."""
    fake = kind()

    def read(timeout=0):
        fake.frames -= 1
        return np.zeros(1280, np.int16) if fake.frames >= 0 else None

    fake.read = read
    assistant = main.Assistant(fake)
    assistant.mic = assistant.detector = assistant.voice = assistant.transcriber = fake
    assistant.voice_id = None
    return assistant, fake


class OnlyWithHint(Fake):
    """Recognition writes "hi, total" until it is told which name to expect."""
    def wake_phrase(self, audio, hint): return "hey turtle" if hint else "hi, total"


class Ears:
    """Voice ID that has learned a voice; `same` says whether this is that voice."""
    def __init__(self, same): self.voiceprint, self.same = np.array([1.0, 0.0]), same
    def embed(self, audio): return np.array([1.0, 0.0]) if self.same else np.array([0.0, 1.0])


sound = [np.zeros(1280, np.int16)] * 30
for voice_id, wakes in ((None, False), (Ears(True), True), (Ears(False), False)):
    assistant, fake = pretend(OnlyWithHint)
    assistant.voice_id = voice_id
    assert assistant.really_said_hey_turtle(sound) is wakes, wakes      # the hint needs your voice too
    assert assistant.really_said_hey_turtle(sound, hint=False) is False
config.VERIFY_WAKE_WORD = False                                         # the words are taken on trust then, a voice never
for voice_id, wakes in ((None, True), (Ears(True), True), (Ears(False), False)):
    assistant, fake = pretend(OnlyWithHint)
    assistant.voice_id = voice_id
    assert assistant.really_said_hey_turtle(sound) is wakes, wakes
    assert assistant.really_said_hey_turtle([]) is True
config.VERIFY_WAKE_WORD = True

assistant, fake = pretend(NotYou)
assert assistant.say("Here is a long answer.") is False and not fake.stopped
fake.spoken = 0
assistant.announce_reminder("Wake up! It's your alarm")
assert fake.spoken == 2 and not fake.stopped      # it rings, then says what it was for

for sentence, cut in (("Here is a long answer.", True), ("Now say Hey Turtle.", False)):
    assistant, fake = pretend(Yes)
    assert assistant.say(sentence) is cut and fake.stopped is cut, sentence
import brain  # noqa: E402
import store  # noqa: E402
import widgets  # noqa: E402

# damaged files never stop Turtle
for content in (b"", b"{", b"null", b"5", b'[{"text": "x"}]', b'[null]', b'{"name": 5, "facts": [1]}', b"\xff\xfe"):
    for name in ("reminders", "memory", "widgets", "settings"):
        (config.DATA_DIR / f"{name}.json").write_bytes(content)
    r = tools.Reminders(config.DATA_DIR / "reminders.json")
    r.pop_due(), r.describe(), r.add("x", minutes=1)
    memory.describe(), memory.add_fact("likes tea")
    settings.save({"GREET_ON_WAKE": True})
    store.read_json(config.DATA_DIR / "widgets.json", dict)
assert (config.DATA_DIR / "reminders.bad").exists()
assert "didn't catch" in r.add("x", minutes=1e9) and "didn't catch" in r.add("x", minutes=-500)

assert action("take the screw shot")["do"] == "screenshot"
assert action("open that screenshot") == {"type": "laptop", "do": "open_screenshot", "value": "last"}
assert action("open the last taken screenshot")["value"] == "last"
assert action("open my screenshots")["value"] == "folder"
assert action("close the windows") == {"type": "own_windows"} and action("close all windows")["do"] == "show_desktop"
assert action("close all")["do"] == "show_desktop" and action("minimise everything")["do"] == "show_desktop"
assert "open and close apps" in tools.quick_reply("what you can do")[0]
for said in ("Opening the screenshot folder.", "Okay, closing it now.", "Screenshot saved in your folder."):
    assert brain.CLAIMS.fullmatch(said), said
for said in ("Opening hours are nine to five.", "The play starts at eight.", "Closing costs vary.",
             "Playing chess every day sharpens your memory.", "You can open it from the Start menu.",
             "Taking breaks helps. Try one each hour."):
    assert not brain.CLAIMS.fullmatch(said), said
import extras  # noqa: E402

assert action("take a note: buy milk, eggs and bread")["text"] == "buy milk, eggs and bread"
assert action("note down that the exam is on Monday")["do"] == "add"
for remark in ("play is important for children", "note that this is only my opinion", "my city is beautiful",
               "turn off your brain and relax they said", "remember when we talked about python"):
    assert tools.quick_reply(remark) is None, remark
assert action("turn off")["type"] == "sleep" and action("turn it off")["type"] == "sleep"
assert action("read my notes")["do"] == "read"
tools.run_actions([action("take a note: first"), action("take a note: second")], reminders)
assert "First. Second." in tools.run_actions([action("read my notes")], reminders)[0][0]
tools.run_actions([action("delete my last note")], reminders)
assert extras.notes() == ["First"]
tools.run_actions([action("delete all my notes")], reminders)
assert extras.notes() == [] and (config.DATA_DIR / "notes_deleted.json").exists()
for sentence, answer in (("what is 12 times 7", "84"), ("15 percent of 80", "12"), ("what's 3.5 plus 4", "7.5"),
                         ("100 divided by 8", "12.5"), ("2 to the power of 8", "256"), ("9 x 9", "81")):
    assert action(sentence)["text"] == f"That's {answer}.", (sentence, action(sentence))
assert "zero" in action("5 divided by 0")["text"]
for sentence, answer in (("what is 3,5 plus 2", "5.5"), ("12,5% of 80", "10"), ("what's 1,500 plus 1", "1501"), ("1,234,567 plus 1", "1234568"), ("0,125 times 8", "1"), ("5, plus 3", "8"),
                         ("1 divided by 30000", "0.0000333"), ("what is two hundred plus three hundred and five", "505"), ("what's 1.5 million divided by 3", "500000"), ("a hundred divided by 4", "25"),
                         ("two thousand five hundred minus 1", "2499"), ("a hundred and fifty thousand times 2", "300000"), ("what's the square root of 16", "4"), ("what is half of 250", "125"),
                         ("three and a half times two", "7"), ("what's a quarter of 80", "20"), ("minus 5 plus 3", "-2"), ("a thousand minus one", "999")):
    assert (action(sentence) or {}).get("text") == f"That's {answer}.", (sentence, action(sentence))
assert "almost zero" in action("1 divided by 9000000000000")["text"]
for sentence in ("what is (-8)**0.5", "what's 9/11", "what is 24/7", "what is a hundred", "what's half", "what is two thousand and twelve", "how much is a million", "what is the square root"):
    assert (action(sentence) or {}).get("type") != "answer", (sentence, action(sentence))       # not a sum, and never a crash
for not_a_sum in ("volume 40", "__import__('os')", "9 to 5", "my number is 12", "24/7 support is nice",
                  "9 to the power of 999999", "1" * 200 + "+1"):
    got = action(not_a_sum)
    assert got.get("type") != "answer", (not_a_sum, got)
assert action("start a focus session") == {"type": "focus", "minutes": 25}
assert action("start a 50 minute focus session")["minutes"] == 50
assert action("flip a coin")["what"] == "coin" and action("tell me a joke")["what"] == "joke"
thinker = brain.Brain(reminders)
thinker.handle("what is 2 plus 2")
assert thinker.handle("say that again")[0] == "That's 4."

watch = extras.BatteryWatch(every=0)
pc_power = extras.pc.power
watch.next_look = 0
for state, warns in (((50, False), False), ((18, False), True), ((17, False), False), ((17, True), False),
                     ((15, False), True), ((None, True), False)):
    extras.pc.power = lambda s=state: s
    assert bool(watch.check()) is warns, state
extras.pc.power = pc_power
import voice  # noqa: E402

for written, spoken in (("It's 3:00 PM.", "It's 3 PM."), ("25\u00b0C & sunny", "25 degrees and sunny"),
                        ("16 GB of RAM, e.g. this", "16 gigabytes of RAM, for example this"), ("pages 3-5", "pages 3 to 5")):
    assert voice.clean_for_speech(written) == spoken, (written, voice.clean_for_speech(written))
soft = voice.soften(np.full(2000, 1000, np.int16), 22050)
assert soft[0] == 0 and soft[-1] == 0 and soft[1000] == 1000 and len(soft) == 2000
assert action("talk slower")["change"] == "slower" and action("use ryan's voice")["name"] == "ryan"
config.SPEAKING_RATE = 1.0
tools.run_actions([action("talk slower")], reminders)
assert config.SPEAKING_RATE == 1.15 and settings.load()["SPEAKING_RATE"] == 1.15
if voice.installed_voices():                      # the voice models are not downloaded on a fresh computer (GitHub)
    tools.run_actions([action("change your voice to ryan")], reminders)
    assert config.PIPER_VOICE == "en_US-ryan-high"
    assert "don't have that voice" in tools.run_actions([action("use batman voice")], reminders)[0][0]
for expression in (0.5, 0.9) if voice.installed_voices() else ():
    config.VOICE_EXPRESSION = expression
    speaker_voice = voice.Voice("en_GB-alan-medium", 1.0)
    assert sum(len(c.audio_int16_array) for c in speaker_voice.piper.synthesize("Hello.", speaker_voice.settings)) > 5000
import mascot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
pet = mascot.Mascot()
for _ in range(5):
    pet.pet()
assert pet.mood() == "happy"
pet.pet()
assert pet.mood() == "hide"
for trick in mascot.TRICKS:
    pet.do_trick(trick)
    assert pet.mood() == trick
    assert not pet.grab().isNull()
pet.do_trick("explode")
assert pet.current_trick() != "explode"
pet.trick_until = pet.happy_until = 0
pet.next_due, pet.low_battery, pet._looked = lambda: {"text": "stretch", "due": time.time() + 65}, lambda: True, 0
pet.walking_allowed, pet.next_walk, start = (lambda: True), 0, pet.x()
pet.tick()
assert pet.countdown().startswith("stretch  1:0") and pet.walk_to is not None
for _ in range(400):
    pet.tick()
assert pet.walk_to is None and pet.x() != start
screen = app.primaryScreen().availableGeometry()
assert screen.left() <= pet.x() <= screen.right() - pet.width()
pet.set_state("listening")
assert pet.mood() == "listening" and pet.walk_to is None
sent = []
pet.command_requested.connect(sent.append)
menu = pet.build_menu()
for item in menu.actions():
    if item.text() in [label for label, _ in mascot.MENU]:
        item.trigger()
assert sent == [sentence for _, sentence in mascot.MENU]
for sentence in sent:
    assert tools.quick_reply(sentence) is not None, sentence       # every menu item works offline
assert action("dance") == {"type": "mascot", "do": "dance"} and action("eat your lettuce")["do"] == "eat"
assert action("stay there")["do"] == "walk_off" and action("walk around")["do"] == "walk_on"
tools.run_actions([action("stay there")], reminders)
assert config.MASCOT_WALKS is False and settings.load()["MASCOT_WALKS"] is False
import pc  # noqa: E402

typed, real_send, real_front = [], pc.send_text, pc.front_window
pc.send_text = lambda text: typed.append(text) or True          # never really type during a test
pc.front_window = lambda: ("Notepad", "Untitled - Notepad")
assert action("type see you at five.") == {"type": "dictate", "text": "see you at five."}
tools.run_actions([action("type Hello, world!")], reminders)
tools.run_actions([{"type": "dictate", "text": "two\nlines\r\there"}], reminders)
assert typed == ["Hello, world! ", "twolineshere "], typed
for kind, title in (("ConsoleWindowClass", "x"), ("CASCADIA_HOSTING_WINDOW_CLASS", "x"), ("Chrome", "Web Terminal")):
    pc.front_window = lambda k=kind, t=title: (k, t)
    assert "terminal" in tools.run_actions([action("type del everything")], reminders)[0][0]
assert len(typed) == 2
pc.front_window = lambda: ("Notepad", "x")
thinker = brain.Brain(reminders)
thinker.ask = lambda prompt: {"say": "ok", "actions": [{"type": "dictate", "text": "sneaky"}]}
thinker.handle("please tell me something interesting about rivers")
assert len(typed) == 2, "the AI must not be able to type"
assert tools.quick_reply("what type of turtle are you") is None and tools.quick_reply("type of turtle") is None
assert ctypes.sizeof(pc._Input) == 40
pc.send_text, pc.front_window = real_send, real_front
import time  # noqa: E402,F811

reminders.items.clear()
tools.run_actions([action("start a focus session")], reminders)
assert len(reminders.items) == 1 and 24 * 60 < reminders.items[0]["due"] - time.time() <= 25 * 60 + 1, reminders.items
junk = (None, "", "25 minutes", -5, 10**30, float("inf"), [1], {"a": 1}, True, "x" * 5000)
pc.front_window, pc.front_is_mine = (lambda: ("Notepad", "x")), (lambda: False)
config.MASCOT_WALKS = True
for kind in ("focus", "pomodoro", "webcheck", "pccheck", "note", "fun", "voice", "mascot", "own_windows", "dictate", "answer", "repeat"):
    for value in junk:
        odd = {"type": kind, "minutes": value, "do": value, "text": value, "what": value, "change": value, "name": value}
        tools.run_actions([odd], reminders)
pc.front_is_mine = lambda: True
assert "Click where" in tools.run_actions([action("type hello")], reminders)[0][0]
for remark in ("type checking in python is confusing", "type safety matters", "type 2 diabetes is common"):
    assert tools.quick_reply(remark) is None, remark
from listener import is_gibberish  # noqa: E402

for noise in ("I'm going to do this again. I'm going to do this again. I'm going to do this again.",
              "my and and and and and and and and"):
    assert is_gibberish(noise), noise
for speech in ("Open Notion, open Chrome and open Spotify.", "No, no, no, stop.", "Remind me to call mum at five.",
               "Play it again. Play it again."):
    assert not is_gibberish(speech), speech
# Every laptop action must really reach its code (a misplaced import once broke all of these).
done = []
real = {name: getattr(pc, name) for name in ("battery", "lock", "screenshot", "open_screenshot", "show_desktop", "close_app")}
for name in real:
    setattr(pc, name, lambda *a, n=name: done.append(n) or f"did {n}")
for sentence, name in (("how much battery do i have", "battery"), ("lock my laptop", "lock"),
                       ("take a screenshot", "screenshot"), ("open that screenshot", "open_screenshot"),
                       ("close all windows", "show_desktop"), ("close chrome", "close_app")):
    said = tools.run_actions([action(sentence)], reminders)[0]
    assert said == [f"did {name}"], (sentence, said)
for name, function in real.items():
    setattr(pc, name, function)
assert tools.run_actions([{"type": "set_reminder", "text": "x", "minutes": "ten"}], reminders)[0] == ["Sorry, I didn't catch when to remind you."]

reminders.items.clear()
assert tools.run_actions([action("how long is left")], reminders)[0] == ["Nothing is running."]
tools.run_actions([action("start a focus session"), action("start a 50 minute focus session")], reminders)
assert len(reminders.items) == 1
assert tools.run_actions([action("how much time is left on my timer")], reminders)[0] == ["50 minutes left on your focus time."]
assert tools.run_actions([action("stop the focus session")], reminders)[0] == ["Cancelled."] and not reminders.items
tools.run_actions([action("start a focus session")], reminders)
assert tools.run_actions([action("cancel the focus timer")], reminders)[0] == ["Cancelled."]
assert tools.quick_reply("how long is the movie") is None and tools.quick_reply("how long do turtles live") is None
assert action("add a note to buy milk")["text"] == "buy milk"
assert action("can you type hello there")["text"] == "hello there"
for sentence, answer in (("what is two plus two", "4"), ("twenty five times four", "100"), ("what is a hundred minus one", "99")):
    assert action(sentence)["text"] == f"That's {answer}.", sentence
thinker.ask = lambda prompt: {"say": "ok", "actions": [{"type": "note", "do": "delete_all"}]}
extras.add_note("keep me")
thinker.handle("tell me about the history of notes in music")
assert "Keep me" in extras.notes()
assert voice.clean_for_speech("on 2026-12-18") == "on 18 December 2026" and voice.clean_for_speech("3-5") == "3 to 5"


if "speaker_voice" in globals():                  # needs a downloaded voice (not on GitHub's fresh computer)
    # Stopping a long answer must not leave a thread waiting forever.
    import threading  # noqa: E402


    class Speakers:
        def __init__(self, **_): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def write(self, block): speaker_voice.stop()


    voice.sd.OutputStream = Speakers
    before = threading.active_count()
    speaker_voice.speak("One sentence here. " * 25)
    deadline = time.time() + 10
    while threading.active_count() > before and time.time() < deadline:
        time.sleep(0.05)
    assert threading.active_count() <= before, "a speaking thread is stuck"
assert action("open cpu") == {"type": "dashboard", "show": True}
assert "Turtle" in tools.quick_reply("who are you")[0] and tools.quick_reply("how are you")[0]
assert action("Bye, have a fun day")["type"] == "sleep" and action("good night")["type"] == "sleep"
assert tools.quick_reply("bye bye bye is a song") is None
for filler in ("And.", "Um, uh...", "So, um"):
    assert main.FILLERS.fullmatch(filler), filler
for real_words in ("Andy", "So what time is it", "Stop", "Yes", "No"):
    assert not main.FILLERS.fullmatch(real_words), real_words
import laptop  # noqa: E402

dimmed, real_brightness = [], laptop.set_brightness
laptop.set_brightness = lambda value: dimmed.append(value) or "ok"
tools.run_actions([{"type": "laptop", "do": "brightness", "value": 2}], reminders)
tools.run_actions([{"type": "laptop", "do": "brightness", "value": 60}], reminders)
laptop.set_brightness = real_brightness
assert dimmed == [10, 60]
assert tools.run_actions([{"type": "laptop", "do": "sleep"}], reminders) == (["I can't do that one yet."], False, True)
assert "lock it" in action("turn off my laptop")["text"] and "lock it" in action("restart the computer")["text"]
# said the way people really say it (from the log)
for words, minutes in (("Put the timer for the five minutes.", 5), ("start a five minute timer", 5), ("set a 10 minute timer", 10),
                       ("put a timer for two hours", 120), ("start a 30 second timer", 0.5)):
    got = tools.quick_reply(words)
    assert got and got[1][0]["type"] == "set_reminder" and got[1][0]["minutes"] == minutes and got[1][0].get("timer"), (words, got)

# two commands in one go (from the log): both are done, in order
got = tools.quick_reply("Cancel the focus mode. Put the timer for the five minutes.")
assert got and [a["type"] for a in got[1]][-1] == "set_reminder" and len(got[1]) == 2, got
got = tools.quick_reply("Add milk to my to-do list. Set a timer for 3 minutes. What time is it?")
assert got is None or len(got[1]) <= 3                                    # a clock question has no action: the brain decides
assert tools.quick_reply("Open notion. Tell me a story about a dragon.") is None   # one part is not a command: the brain decides
assert tools.quick_reply("Hello there. Nice day.") is None
assert tools.quick_reply("Check the security of example.com. Set a timer for 5 minutes.") is None     # a security check is never mixed in
assert tools.quick_reply("Start the practice lab. Set a timer for 5 minutes.") is None
assert tools.quick_reply("Open the music. Play the music.") is None or len(tools.quick_reply("Open the music. Play the music.")[1]) == 1
assert tools.quick_reply("Play the music. Play the music.") is None or len(tools.quick_reply("Play the music. Play the music.")[1]) == 1

# a reminder whose time is nonsense is refused, never an error
for bad in ("ten", float("nan"), float("inf"), 1e300, None, [5]):
    assert "didn't catch" in tools.Reminders().add("x", minutes=bad), bad

print("all command checks passed")

# more ways of saying the same thing (found by trying many paraphrases)
for words, kind in (("could you open notion for me", "open_app"), ("I want to open notion", "open_app"), ("I'd like to open notion", "open_app"),
                    ("do you know what time it is", None), ("which day is today", None),
                    ("set a reminder for 5 pm to call mom", "set_reminder"), ("I need a reminder to call mom at 5 pm", "set_reminder"),
                    ("remind me at five pm to call mom", "set_reminder"), ("ping me in 10 minutes to stretch", "set_reminder"),
                    ("wake me up at seven", "set_reminder"), ("set alarm seven in the morning", "set_reminder"),
                    ("write down buy cables", "note"), ("jot down buy cables", "note"), ("joke", "fun"), ("focus for 25 minutes", "focus"),
                    ("laptop status", "dashboard"), ("how's my pc", "dashboard"), ("capture the screen", "laptop"), ("grab my screen", "laptop")):
    got = tools.quick_reply(words)
    assert got and (kind is None or got[1][0]["type"] == kind), (words, got)
clock = tools.quick_reply("remind me at five pm to call mom")[1][0]
assert clock["at"] == "5 pm" and clock["text"] == "call mom", clock
assert tools.quick_reply("wake me up at seven")[1][0]["at"] == "7", tools.quick_reply("wake me up at seven")
assert tools.quick_reply("set alarm seven in the morning")[1][0]["at"] == "7 am"
assert tools.quick_reply("remind me in five minutes to stretch")[1][0]["minutes"] == 5            # "five" here is minutes, not o'clock
assert tools.quick_reply("set a timer for two hours")[1][0]["minutes"] == 120
for words in ("focus", "I want to watch the football", "I need to buy milk", "write down", "joke of the day is hard to find"):
    got = tools.quick_reply(words)
    assert not got or got[1][0]["type"] not in ("focus", "open_app", "note"), (words, got)

for words, do in (("show my tasks", "show"), ("add milk to my tasks", "add"), ("read my tasks", "read")):
    got = tools.quick_reply(words)
    assert got and got[1][0]["type"] == "todo" and got[1][0]["do"] == do, (words, got)

# said twice (as heard in real life) is done once; "lay the music" is "play the music"
twice = tools.quick_reply("Open the music. Hey Turtle, open the music.")
assert twice == tools.quick_reply("Open the music"), twice
assert tools.quick_reply("Lay the music")[1][0]["type"] == "play_music", tools.quick_reply("Lay the music")
assert tools.quick_reply("Hello there. Nice day.") is None

import agenda as _agenda, datetime as _dt
assert "too far" in _agenda.add("dentist", _dt.date(9999, 12, 31), "5 pm")
assert "too far" in _agenda.add("dentist", _dt.date(1, 1, 1))
print("far dates: ok")

# typed on a phone: misspelt volume and brightness still work (also from Telegram)
for phrase, expect in (("Valume 50%", ("volume", 50)), ("set the brightnes to fifty", ("brightness", 50)),
                       ("set the britness to 70", ("brightness", 70)), ("set the mode to turbo", ("mode", "turbo")),
                       ("change mode to silent", ("mode", "silent")), ("keys off", ("keyboard", 0))):
    got = tools.quick_reply(phrase, remote=True)
    assert got and (got[1][0]["do"], got[1][0]["value"]) == expect, (phrase, got)
print("misspelt settings: ok")

# "p.m." with dots keeps its meaning; a complaint is not a new reminder; written messages to your own phone
for phrase, at in (("remind me at 2 p.m.", "2 pm"), ("Remind me to call mom at 5 P.M.", "5 pm"), ("set an alarm for 7 a.m.", "7 am"),
                   ("wake me up at 9 p.m.", "9 pm")):
    assert tools.quick_reply(phrase)[1][0]["at"] == at, (phrase, tools.quick_reply(phrase))
for phrase in ("I said you remind me at 2 p.m., but you didn't.", "why didn't you remind me at 2"):
    assert tools.quick_reply(phrase) is None, phrase
assert tools.quick_reply("remind me to ask why at 5 pm")[1][0]["text"] == "ask why"
for phrase in ("Send me a message and say dinner is ready.", "send a message to my telegram saying dinner is ready."):
    assert tools.quick_reply(phrase)[1] == [{"type": "telegram", "do": "message", "say": "dinner is ready."}], (phrase, tools.quick_reply(phrase))
assert tools.quick_reply("can you send a voice message to my telegram")[1][0]["do"] == "call"
print("dots, complaints and messages: ok")
