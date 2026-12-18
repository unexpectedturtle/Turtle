"""Sentences that once did the wrong thing, plus reminders. Run: python tests/test_commands.py"""

import datetime as dt
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: F401,E402  (must come before any Turtle module)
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
assert action("set alarm 6am")["at"] == "6am"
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
    def transcribe(self, audio, prompt=None): return "i total"
    def speak(self, text, on_level=None):
        self.spoken += 1
        self.frames = 3
        on_level(0.5)


class Yes(Fake):
    def transcribe(self, audio, prompt=None): return "hey turtle"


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


assistant, fake = pretend(NotYou)
assert assistant.say("Here is a long answer.") is False and not fake.stopped
fake.spoken = 0
assistant.announce_reminder("Wake up! It's your alarm")
assert fake.spoken == 3 and not fake.stopped, fake.spoken

for sentence, cut in (("Here is a long answer.", True), ("Now say Hey Turtle.", False)):
    assistant, fake = pretend(Yes)
    assert assistant.say(sentence) is cut and fake.stopped is cut, sentence
print("all command checks passed")
