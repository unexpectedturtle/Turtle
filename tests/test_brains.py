"""How Turtle talks to Claude and to the offline AI: what is sent, broken answers, and who takes over when one fails."""
import datetime as dt
import json
import subprocess
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brain  # noqa: E402

real_claude, real_ollama = brain.ask_claude, brain.ask_ollama       # isolate switches them off; here only the wire is pretend
import isolate  # noqa: F401,E402  (keeps your real data safe)

import briefing  # noqa: E402
import clip  # noqa: E402
import config  # noqa: E402
import requests  # noqa: E402
import screen  # noqa: E402
import tools  # noqa: E402
import webcheck  # noqa: E402

brain.ask_claude, brain.ask_ollama = real_claude, real_ollama
sent = []


def claude_says(output, error=""):
    def run(command, **options):
        sent.append((command, options))
        if isinstance(output, Exception):
            raise output
        return types.SimpleNamespace(stdout=output, stderr=error)
    brain.subprocess = types.SimpleNamespace(run=run, CREATE_NO_WINDOW=0)


def ollama_says(content):
    def post(url, json=None, timeout=None):
        sent.append((url, json))
        if isinstance(content, Exception):
            raise content
        return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"message": {"content": content}})
    brain.requests = types.SimpleNamespace(post=post, RequestException=requests.RequestException)


def wrapped(answer, **more):
    return json.dumps({"result": answer, **more})


online = [True]
brain.internet_available = lambda timeout=1.5: online[0]
good = '{"say": "Paris.", "actions": []}'
offline = '{"say": "From the offline AI.", "actions": []}'


def turtle():
    sent.clear()
    return brain.Brain(tools.Reminders())


# ------------------------------------------------------------------ what Claude is sent
claude_says(wrapped(good)), ollama_says(offline)
one = turtle()
assert one.ask("What is the capital of France?")["say"] == "Paris." and one.last_source == "claude"
command, options = sent[0]
assert command[command.index("--tools") + 1] == "" and "--strict-mcp-config" in command      # it can touch nothing itself
assert options["input"] == "What is the capital of France?" and options["input"] not in command  # never on the command line
assert options["cwd"] == config.DATA_DIR and options["timeout"] == config.CLAUDE_TIMEOUT and not options.get("shell")

# ------------------------------------------------------------------ Claude fails in every way: the offline AI answers
for output, wait in ((wrapped("Please log in", is_error=True), 900), (wrapped("Overloaded", is_error=True), 120), (wrapped(""), 120), (wrapped("  "), 120),
                     ("", 120), ("not json", 120), ("null", 120), ("[]", 120), (subprocess.TimeoutExpired("claude", 45), 120),
                     (FileNotFoundError("no claude"), 120)):
    claude_says(output)
    one = turtle()
    assert one.ask("Hi")["say"] == "From the offline AI." and one.last_source == "ollama", output
    assert abs(one.claude_skip_until - time.time() - wait) < 5, (output, one.claude_skip_until - time.time())
    before = len(sent)
    one.ask("Hi again")
    assert len(sent) == before + 1                                  # doesn't wait for a broken Claude each time
online[0] = False
claude_says(wrapped(good))
one = turtle()
assert one.ask("Hi")["say"] == "From the offline AI." and len(sent) == 1        # no internet: Claude isn't even tried
online[0] = True

claude_says(RuntimeError("down"))
for broken in (requests.ConnectionError("off"), "", "   "):
    ollama_says(broken)
    one = turtle()
    answer, sleep = one.handle("Tell me something about owls")
    assert "can't think right now" in answer and not sleep and one.last_source == "none", (broken, answer)

# ------------------------------------------------------------------ strange answers never break anything
for text, say in (('```json\n{"say": "Hi", "actions": []}\n```', "Hi"), ('Sure! {"say": "Hi"} bye', "Hi"), ('{"say": null, "actions": "x"}', ""),
                  ('{"say": 5, "actions": [1, null, {"type": "sleep"}]}', "5"), ("{broken", "{broken"), ("[1]", "[1]"), ("", ""), (None, "")):
    reply = brain.parse_reply(text)
    assert reply["say"] == say and all(isinstance(a, dict) for a in reply["actions"]), (text, reply)

# ------------------------------------------------------------------ the status shown at start-up
for output, status in ((wrapped(good), "ok"), (wrapped("Not logged in", is_error=True), "Not logged in"),
                       (FileNotFoundError(), "Claude Code is not installed")):
    claude_says(output)
    assert brain.claude_status() == status
ollama_says(requests.ConnectionError("off"))
brain.warm_up_ollama()                                              # must not raise

# ------------------------------------------------------------------ copied text, the screen, translating: only talk
trap = '{"say": "Summary.", "actions": [{"type": "open_app", "name": "notion"}]}'
claude_says(wrapped(trap)), isolate.opened.clear()
clip.copied_text = lambda: ("A long page about owls.", "")
screen.read_front = lambda: ("Notes", "Some words", "")
for words, action in (("summarise this", {"type": "copied", "do": "summarise"}), ("translate this", {"type": "copied", "do": "translate", "to": "Spanish"}),
                      ("what's on my screen", {"type": "screen", "do": "explain"})):
    one, said = turtle(), []
    job = one._copied if action["type"] == "copied" else one._screen
    assert job(words, action, said.append) == "Summary." and one.private and len(said) == 1, words
assert not isolate.opened
claude_says(wrapped('{"say": "", "actions": []}'))
assert turtle()._copied("summarise this", {"do": "summarise"}, None).startswith("Sorry")
assert turtle()._screen("what's on my screen", {"do": "explain"}, None).startswith("Sorry")

# ------------------------------------------------------------------ a check of a website starts only after a clear yes
checked = []
webcheck.run = lambda address, said, show=None: checked.append(address) or "Report."
for answer, runs in (("Yes, it's mine.", True), ("I do have permission", True), ("I have their permission", True), ("go ahead", True), ("No.", False),
                     ("don't check it", False), ("what time is it", False), ("yes but it belongs to my neighbour", False), ("maybe", False)):
    one = turtle()
    one.ask = lambda prompt, system=None: {"say": "Hm.", "actions": []}
    assert "permission to check it" in one._webcheck("check example.com", {"url": "example.com"}, None)
    checked.clear()
    one.handle(answer)
    assert bool(checked) is runs, answer
    checked.clear()
    one.handle("yes")
    assert not checked, "a yes counts only once"
one = turtle()
one._webcheck("check example.com", {"url": "example.com"}, None)
one.pending = (time.time() - 91, one.pending[1])                    # a minute and a half later: too late
one.ask = lambda prompt, system=None: {"say": "Hm.", "actions": []}
one.handle("yes")
assert not checked

# ------------------------------------------------------------------ the greeting fits the hour; the weather may fail


class Clock(dt.datetime):
    hours = 0

    @classmethod
    def now(cls, tz=None): return cls(2026, 12, 22, cls.hours, 5)


briefing.dt = types.SimpleNamespace(datetime=Clock)
briefing.weather = lambda real=briefing.weather: ""
for hour, hello in ((0, "Good evening"), (3, "Good evening"), (5, "Good morning"), (11, "Good morning"), (12, "Good afternoon"), (17, "Good afternoon"), (18, "Good evening")):
    Clock.hours = hour
    assert briefing.text(tools.Reminders()).startswith(hello), (hour, briefing.text(tools.Reminders()))
print("brains: ok")
