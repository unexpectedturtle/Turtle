"""Clicking buttons, habits and nudges. Nothing on the real screen is pressed here."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import time

import brain
import clicker
import config
import habits
import memory
import proactive
import screen
import store
import todo
import tools

pressed = []
clicker.press = lambda handle, name: pressed.append(name) or f"ok {name}"
clicker.spotify_window = lambda: 1
screen.window_in_front = lambda: (1, "Some window")

assert tools.quick_reply("click the play button")[1] == [{"type": "click", "do": "press", "target": "play"}]
for words in ("open Spotify and like this song", "like this song", "Save this track."):
    assert tools.quick_reply(words)[1] == [{"type": "click", "do": "like", "target": ""}], (words, tools.quick_reply(words))
assert clicker.run({"do": "press", "target": "play"}) == "I pressed play."
assert clicker.run({"do": "like"}) == "Liked it." and pressed[-1] == "Add to Liked Songs"
pressed.clear()
for target in ("delete", "send", "buy now", "OK", "shut down", "allow", "yes", ""):
    assert "won't press" in clicker.run({"do": "press", "target": target}) and not pressed, target
for action in ({"type": "click", "do": "press", "target": "play"}, {"type": "nudges", "on": False}):
    assert not brain.allowed(action) and not brain.from_phone(action), action
for words in ("what's wrong on my screen?", "What is wrong with this window"):
    assert tools.quick_reply(words)[1] == [{"type": "screen", "do": "error"}], words

assert "haven't noticed" in habits.describe()
morning = dt.datetime.now().replace(hour=8, minute=0) - dt.timedelta(days=1)
store.write_json(config.DATA_DIR / "habits.json", [{"what": "open notion", "at": (morning - dt.timedelta(days=d)).timestamp()} for d in range(3)])
assert habits.describe("morning") == "What you usually do in the morning: open notion, 3 days."
assert "haven't noticed" in habits.describe("evening")
habits.note([{"type": "play_music", "query": "something private"}, {"type": "answer", "text": "secret"}])
saved = (config.DATA_DIR / "habits.json").read_text()
assert "play music" in saved and "private" not in saved and "secret" not in saved
assert tools.quick_reply("what do I usually do in the morning?")[1] == [{"type": "habits", "part": "morning"}]
memory.forget_all()
assert not habits.load()

noon = dt.datetime.now().replace(hour=12)
todo.add("homework")
assert todo.tasks()[0]["added"] and proactive.nudge(noon) is None              # brand new: no nudge
store.write_json(config.DATA_DIR / "todo.json", [{"text": "Homework", "done": False, "added": time.time() - 5 * 86400}, {"text": "Old, no date", "done": False}])
assert proactive.nudge(noon.replace(hour=23)) is None and proactive.nudge(noon.replace(hour=3)) is None      # quiet hours
assert "Homework has been on your list for" in proactive.nudge(noon)
assert proactive.nudge(noon) is None                                           # once a day
proactive.switch(False)
assert proactive.nudge(noon + dt.timedelta(days=1)) is None
print("clicking, habits and nudges: ok")
