"""Answering Turtle's questions, and "delete my notes" (from real talk in the log)."""
import time

import isolate  # noqa: F401  (throwaway data folder)
import brain
import tools

HINT = "You just asked the user"


def prompt_after(turtle_said, answer="Unexpected turtle."):
    b = brain.Brain(tools.Reminders())
    b.history, b.last_talk = [("Open my profile on GitHub.", turtle_said)], time.time()
    return b._build_prompt(answer)


assert HINT in prompt_after("I don't know your username. Tell me your username and I'll open your profile.")
assert HINT in prompt_after("What is your GitHub username?")
assert HINT in prompt_after("Which city? I can add the weather.")
assert HINT not in prompt_after("Opening Notion.")
for offer in ("Opening Spotify. Anything else?", "Opening Spotify. What can I do next?",
              "Unexpected, but I'll take it. Is there something I can help you with?"):
    assert HINT not in prompt_after(offer), offer
assert HINT not in brain.Brain(tools.Reminders())._build_prompt("hello")

# "delete my notes" doesn't say which: ask, never guess and delete.
for said in ("Delete my notes.", "Delete my nodes.", "clear the notes"):
    say, actions = tools.quick_reply(tools.fix_misheard(said))
    assert actions[0]["type"] == "answer" and "delete all my notes" in actions[0]["text"], (said, actions)

# "add a note ..." then "delete that note" means the one just added.
reminders = tools.Reminders()
tools.run_actions(tools.quick_reply("take a note: keep me")[1], reminders)
for said in ("Delete that note.", "delete the note", "remove this note", "Delete that node."):
    tools.run_actions(tools.quick_reply("add a note: homework")[1], reminders)
    quick = tools.quick_reply(tools.fix_misheard(said))
    assert quick and quick[1] == [{"type": "note", "do": "delete_last"}], (said, quick)
    tools.run_actions(quick[1], reminders)
    left = tools.run_actions(tools.quick_reply("read my notes")[1], reminders)[0]
    assert "keep me" in " ".join(left).lower() and "homework" not in " ".join(left).lower(), (said, left)

assert tools.fix_misheard("Read my nodes.") == "Read my notes."
assert tools.fix_misheard("Add to the nodes.") == "Add to the notes."
for kept in ("send it to the nodes in the network", "what are nodes"):     # networking homework stays as it is
    assert tools.fix_misheard(kept) == kept, kept
# Everyday wordings that should be instant, not left to the AI.
for said, kind, detail in (("no thanks", "sleep", None), ("No thank you.", "sleep", None),
                           ("read my note", "note", "read"), ("set timer 5 minutes", "set_reminder", None),
                           ("turn up the volume", "media", "volume_up"), ("increase the volume", "media", "volume_up"),
                           ("turn down the music", "media", "volume_down"), ("turn on the next music", "media", "next"),
                           ("can you stop the music", "media", "play_pause_off")):
    quick = tools.quick_reply(said)
    assert quick and quick[1] and quick[1][0]["type"] == kind, (said, quick)
    assert detail is None or detail in (quick[1][0].get("do"), quick[1][0].get("key")), (said, quick)
assert tools.quick_reply("set timer 5 minutes")[1][0]["minutes"] == 5
for said in ("tell me the time", "can you tell me what time it is", "what's the time please"):
    quick = tools.quick_reply(said)
    assert quick and quick[0].startswith("It's "), (said, quick)
assert tools.quick_reply("tell me the time in Tokyo") is None          # that one is for the AI
# The offline AI invents jobs for words that ask for nothing: those jobs are dropped.
import json  # noqa: E402
brain.internet_available = lambda *a: False
brain.ask_ollama = lambda *a: json.dumps({"say": "Okay.", "actions": [{"type": "laptop", "do": "brightness_change", "value": 20}]})
done = []
tools.run_actions = lambda actions, reminders: (done.extend(actions), ([], False, False))[1]
for said in ("nope", "No, nothing.", "cool"):
    brain.Brain(tools.Reminders()).handle(said)
assert done == [], done
brain.Brain(tools.Reminders()).handle("it is too dark in here")
assert done and done[0]["do"] == "brightness_change", done
# Keyboard colour on lamp-array keyboards: the exact messages, with no real keyboard touched.
import aura  # noqa: E402
sent = []


class FakeHid:
    def HidD_GetFeature(self, handle, data, length):
        data[1] = 8                                   # "I have 8 lamps"
        return 1

    def HidD_SetFeature(self, handle, data, length):
        sent.append(list(data)[:10])
        return 1


aura._hid, aura._open = FakeHid(), lambda path: 1
aura._kernel = type("K", (), {"CloseHandle": lambda self, handle: 1})()
aura.interfaces = lambda: [("kb", 0x19B6, 0x59, 51)]
assert aura.set_colour((0, 0, 255))
assert sent == [[6, 0, 0, 0, 0, 0, 0, 0, 0, 0], [5, 1, 0, 0, 7, 0, 0, 0, 255, 255]], sent
print("All follow-up tests passed.")
