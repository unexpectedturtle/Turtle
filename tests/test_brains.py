"""How Turtle talks to Claude and to the offline AI: what is sent, broken answers, and who takes over when one fails."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import json
import logging
import os
import subprocess
import time
import types

import requests

import brain
import briefing
import clip
import config
import screen
import tools
import webcheck

brain.ask_claude, brain.ask_ollama = isolate.real_ask_claude, isolate.real_ask_ollama       # only the wire is pretend here
sent = []


def claude_says(output, error=""):
    def run(command, **options):
        sent.append((command, options))
        if isinstance(output, Exception):
            raise output
        return types.SimpleNamespace(stdout=output, stderr=error)
    brain.subprocess = types.SimpleNamespace(run=run, CREATE_NO_WINDOW=0, TimeoutExpired=subprocess.TimeoutExpired)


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
safe_mode_before = os.environ.get("CLAUDE_CODE_SAFE_MODE")
one = turtle()
assert one.ask("What is the capital of France?")["say"] == "Paris." and one.last_source == "claude"
command, options = sent[0]
assert command[command.index("--tools") + 1] == "" and "--strict-mcp-config" in command      # it can touch nothing itself
assert options["input"] == "What is the capital of France?" and options["input"] not in command  # never on the command line
assert options["cwd"] == config.DATA_DIR and options["timeout"] == config.CLAUDE_TIMEOUT and not options.get("shell")
# safe mode skips the plugins and memory notes (about 1,900 tokens per question); it goes through the environment, as an older Claude Code would reject a flag
assert options["env"]["CLAUDE_CODE_SAFE_MODE"] == "1" and "--safe-mode" not in command
assert options["env"]["PATH"] == os.environ["PATH"]                  # the rest of the environment stays, or the login and `claude` would break
assert os.environ.get("CLAUDE_CODE_SAFE_MODE") == safe_mode_before                      # Turtle's own environment is left alone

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
# A slow Claude: Python's own error repeats the whole command. That is no line for the log, and a "log in" in it is no login problem.
lines = []
catcher = logging.Handler()
catcher.emit = lambda record: lines.append(record.getMessage())
logging.getLogger("turtle.brain").addHandler(catcher)
for system in (None, brain.PLAIN_PROMPT):
    lines.clear()
    claude_says(subprocess.TimeoutExpired([config.CLAUDE_EXE, "-p", "--system-prompt", brain.SYSTEM_PROMPT + " log in"], 45))
    one = turtle()
    assert one.ask("Hi", system)["say"]
    assert 100 < one.claude_skip_until - time.time() <= 120, one.claude_skip_until - time.time()
    assert len(lines) == 1 and len(lines[0]) < 120, lines
for problem, wait in (("Not logged in \u00b7 Please run /login", 900), ("Invalid API key \u00b7 Please run /login", 900), ("The catalogue is closed", 120), ("a blogging error", 120),
                      ("You've hit your limit \u00b7 resets 10pm (Asia/Baku)", 900), ("You've hit your weekly limit \u00b7 resets Dec 27, 3am", 900), ("Claude AI usage limit reached|1735261200", 900), ("No limit to this error", 120)):
    claude_says(wrapped(problem, is_error=True))
    one = turtle()
    one.ask("Hi")
    assert abs(one.claude_skip_until - time.time() - wait) < 5, problem
logging.getLogger("turtle.brain").removeHandler(catcher)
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

# cut off in the middle (the offline AI may only write so much), or with a slip in it: Turtle never reads out the code around the words
for text, say in (('{"say": "Owls are birds. They hunt at night. Some of th', "Owls are birds. They hunt at night."),
                  ('{"say": "He said \\"hi\\". Then he le', 'He said "hi".'), ('{"say": "It is 5', brain.LOST), ('{"say":', brain.LOST),
                  ('{"say": "Paris.", "actions": []', "Paris."), ('{"say": "Paris.",}', "Paris."), ('{"say": "One.\nTwo.", "actions": []}', "One.\nTwo."),
                  ('{"say": "Caf\\u00e9 is nice. Caf\\u00', "Caf\u00e9 is nice."), ('{"say": "Paris.", "actions": []} {"say": "Rome."}', "Paris."),
                  ('{"say": "Okay, I will remind you.", "actions": [{"type": "set_reminder", "text": "call mo', brain.LOST),
                  ('{"say": "Okay, done.", "actions": [{"type": "sleep"}, ]}', brain.LOST),
                  ('An object like {"name": "x"} holds a name.', 'An object like {"name": "x"} holds a name.')):
    reply = brain.parse_reply(text)
    assert reply["say"] == say and reply["actions"] == [], (text, reply)
half = brain.parse_reply(r'{"say": "Great \ud83d job \ud83d\ude00", "actions": [{"type": "note", "do": "add", "text": "a\udc00b", "more": ["\ud83d"]}]}')
assert half["say"].encode("utf-8") and "\U0001f600" in half["say"] and str(half["actions"]).encode("utf-8"), half       # half an emoji can't be saved or shown
assert brain.tidy({"say": "Hi \ud83d", "actions": []})["say"].encode("utf-8") and brain.tidy("Hi \ud83d")["say"].encode("utf-8")
assert brain.parse_reply('Here you are: {"questions": [{"q": "a", "a": "b"}]}')["questions"]                    # the quiz still finds its questions

claude_says(RuntimeError("down"))
for answer, said in (('{"answer": "It is Paris."}', "It is Paris."), ("{}", brain.LOST), ('{"say": "", "actions": []}', brain.LOST),
                     ('{"say": "Sure.", "actions": [{"type": "note", "do": "add", "text": "half a no', brain.LOST)):
    ollama_says(answer)
    assert turtle().handle("Tell me something about owls")[0] == said, answer               # never silence, never a claim without the job
real_search, tools.web_search = tools.web_search, lambda query: "Nothing useful."
answers = ['{"say": "Let me check.", "actions": [{"type": "web_search", "query": "owls"}]}', '{"say": "", "actions": [{"type": "web_search", "query": "owls again"}]}']
one = turtle()
one.ask = lambda prompt, system=None: brain.parse_reply(answers.pop(0))
assert "couldn't find" in one.handle("Tell me something about owls")[0] and not answers
tools.web_search = real_search

# ------------------------------------------------------------------ a field that is null is a field that is missing: nobody wants a note called "None"
import extras
import memory
import todo
reminders = tools.Reminders()
for action, expected in (({"type": "note", "do": "add", "text": None}, "What should the note say?"), ({"type": "todo", "do": "add", "text": None}, "What should I add"),
                         ({"type": "remember", "fact": None}, ""), ({"type": "answer", "text": None}, ""), ({"type": "widget", "kind": None, "show": None}, "Here's your all widget."),
                         ({"type": "calendar", "do": "add", "text": None, "date": "2030-01-15"}, "What should I put")):
    said = " ".join(tools.run_actions([action], reminders)[0])
    assert expected in said and "None" not in said, (action, said)
assert not extras.notes() and not todo.open_tasks() and not memory.load()["facts"]
assert "every day" in reminders.add("tea", at="09:00", repeat=" Daily ") and reminders.items[0]["repeat"] == "daily"      # small AIs write it like this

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
