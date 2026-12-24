"""Every online command with a broken internet: a plain answer, in time. No silence, no error text, no waiting for ever."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import importlib.util
import socket
import subprocess
import sys
import time
import types

import ddgs
import requests

import brain
import config
import media
import tools

config.WEATHER_CITY = "London"
config.ONLINE_SECONDS = 0.6                              # the test doesn't wait for the real ten seconds
SLOW = 4                                                 # how long a dead name lookup takes here (really about twelve)
media.spotify_title = lambda: None


class Page:
    def __init__(self, status, text, data=None):
        self.status_code, self.text, self.data = status, text, data

    def json(self):
        if self.data is None:
            raise requests.exceptions.JSONDecodeError("Expecting value", self.text, 0)
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def down(*args, **kwargs):
    raise requests.ConnectionError("Max retries exceeded with url: /v1/search?name=London (Failed to resolve)")


def dead_lookup(*args, **kwargs):
    time.sleep(SLOW)
    raise socket.gaierror(11001, "getaddrinfo failed")


def search_engine(answer):
    """DuckDuckGo behaves like this for texts, news and videos."""
    class Engine:
        text = news = videos = staticmethod(answer)
    return Engine


real_get, real_lookup = requests.get, socket.getaddrinfo
TROUBLE = {
    "no network": (down, real_lookup, down),
    "Wi-Fi without internet": (real_get, dead_lookup, dead_lookup),
    "a login page": (lambda *a, **k: Page(200, "<html>Please sign in to the hotel Wi-Fi</html>"), real_lookup, lambda *a, **k: []),
    "server trouble": (lambda *a, **k: Page(500, "{}", {"error": True}), real_lookup, lambda *a, **k: [{}, {"title": None, "href": None, "body": None, "content": None}]),
}
prompts = []


def ai(self, prompt, system=None):
    """The AI: first it wants to search the web, then it answers with what it got."""
    prompts.append(prompt)
    self.last_source = "claude"
    if "web_search again" in prompt:                      # with results, or told that the web gave no answer
        return {"say": "I couldn't look that up.", "actions": []}
    return {"say": "Let me check.", "actions": [{"type": "web_search", "query": "owls"}]}


brain.Brain.ask = ai
brain.internet_available = lambda timeout=1.5: False
# what you say: (a word that must be in the answer, how many lookups it may take one after the other)
COMMANDS = {"what's the weather": ("weather", 1), "give me my briefing": ("weather", 1), "cybersecurity news": ("news", 1),
            "play thunderstruck": ("internet", 2), "play thunderstruck on youtube": ("internet", 1),
            "tell me something new about owls": ("look that up", 1)}
for name, (get, lookup, engine) in TROUBLE.items():
    requests.get, socket.getaddrinfo, ddgs.DDGS = get, lookup, search_engine(engine)
    for words, (expected, lookups) in COMMANDS.items():
        turtle, isolate.opened[:] = brain.Brain(tools.Reminders()), []
        started = time.time()
        said = turtle.handle(words, say_now=lambda sentence: None)[0]
        took = time.time() - started
        assert expected in said and not any(bad in said for bad in ("{", "Error", "http", "None", "Max retries")), (name, words, said)
        assert took < lookups * config.ONLINE_SECONDS + 1, (name, words, round(took, 1))
        assert not isolate.opened, (name, words, isolate.opened)                     # no browser window with "No internet"
requests.get, socket.getaddrinfo = real_get, real_lookup

# ------------------------------------------------------------------ "is the internet there?" itself: quick, and a no is remembered for a moment
spec = importlib.util.spec_from_file_location("brain_itself", brain.__file__)
own = importlib.util.module_from_spec(spec)
spec.loader.exec_module(own)
asked = []
socket.getaddrinfo = lambda *a, **k: asked.append(a) or dead_lookup()
started = time.time()
assert own.internet_available(0.3) is False and time.time() - started < 1.5, time.time() - started
started = time.time()
assert own.internet_available(0.3) is False and time.time() - started < 0.1 and len(asked) == 1        # not looked up for every question
own.offline_until = 0
socket.getaddrinfo = real_lookup
own.socket = types.SimpleNamespace(create_connection=lambda *a, **k: types.SimpleNamespace(close=lambda: None))
assert own.internet_available(0.3) is True

# ------------------------------------------------------------------ Claude hangs and leaves a child behind that keeps its output open
config.CLAUDE_TIMEOUT = 1
child = "import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(9)']); time.sleep(20)"
own.subprocess = types.SimpleNamespace(run=lambda command, **options: subprocess.run([sys.executable, "-c", child], **options),
                                       CREATE_NO_WINDOW=subprocess.CREATE_NO_WINDOW, TimeoutExpired=subprocess.TimeoutExpired)
own.ask_ollama, own.SPARE_SECONDS = lambda prompt, *system: '{"say": "From the offline AI.", "actions": []}', 1
turtle, started = own.Brain(tools.Reminders()), time.time()
assert turtle.ask("Hi")["say"] == "From the offline AI." and time.time() - started < 4, time.time() - started
print("no internet: ok")
