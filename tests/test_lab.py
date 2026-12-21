"""The practice lab: weak on purpose, but only on this laptop, and only for the right visitor."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import http.client
import socket
import time

import brain
import config
import lab
import store
import tools

reminders = tools.Reminders()
saved = []
practice = lab.Lab(save=saved.append)
assert not practice.running and "not running" in practice.stop()


def get(path, host=None, method="GET", port=None):
    connection = http.client.HTTPConnection("127.0.0.1", port or practice.server.server_address[1], timeout=5)
    connection.request(method, path, headers={"Host": f"127.0.0.1:{practice.server.server_address[1]}" if host is None else host})
    answer = connection.getresponse()
    body = answer.read().decode("utf-8", "replace")
    headers = dict(answer.getheaders())
    connection.close()
    return answer.status, headers, body


said = practice.start(port=0)
assert practice.running and "practice lab is open" in said and "Task 1 of 5" in said, said

# ---- safety: loopback only, and only for the right Host
assert practice.server.server_address[0] == "127.0.0.1"
for host in ("evil.example.com", "192.168.1.5:8765", "127.0.0.1.evil.com", "", "localhost.evil.com"):
    assert get("/", host=host)[0] == 403, (host, get("/", host=host)[0])
assert get("/", host=f"localhost:{practice.server.server_address[1]}")[0] == 200
assert get("/x", method="POST")[0] == 405
assert "Practice Lab" in get("/")[2]
other = socket.socket()
try:                                            # a second lab does not fight for the same port
    assert "already open" in practice.start()
finally:
    other.close()

# ---- the five weaknesses work, and nothing more than that
status, headers, body = get("/")
assert headers[lab.DEBUG_HEADER] == lab.flag_text(0)
assert "Disallow: /private-backup/" in get("/robots.txt")[2]
assert lab.flag_text(1) in get("/private-backup/")[2]
assert "<script>alert(1)</script>" in get("/search?q=%3Cscript%3Ealert(1)%3C/script%3E")[2]      # not escaped: the weakness
assert lab.flag_text(2) in get("/search?q=%3Cscript%3Ealert(1)%3C/script%3E")[2]
assert lab.flag_text(2) not in get("/search?q=cats")[2]
assert get("/login?user=admin&password=wrong")[0] == 401
assert lab.flag_text(3) not in get("/login?user=admin&password=guess")[2]
assert lab.flag_text(3) in get("/login?user=admin%27%20OR%201%3D1%20--%20&password=x")[2]
assert get("/login?user=admin%27%3B%20DROP%20TABLE%20users%3B%20--&password=x")[0] in (401, 500)   # one statement only
assert lab.flag_text(3) in get("/login?user=admin%27%20OR%201%3D1%20--%20&password=x")[2]          # the table is still there
assert "Database error" in get("/login?user=%27&password=x")[2]
assert get("/admin?user=admin&pass=nope")[0] == 401 and lab.flag_text(4) in get("/admin?user=admin&pass=password")[2]
assert get("/../../etc/passwd")[0] == 404 and get("/C:/Windows/win.ini")[0] == 404                # no file reading at all
assert get("/" + "a" * 5000)[0] == 404

# ---- the lessons
assert "not the flag" in practice.answer("banana")
assert practice.hint().startswith("In Chrome") and "last hint" in practice.hint() and "last hint" in practice.hint()
assert "after you find the flag" in practice.fix()
right = practice.answer("the flag is Amber, Falcon-River!")
assert right.startswith("Correct!") and "debug or internal headers" in right and "Task 2 of 5" in right, right
assert saved == [1] and practice.level == 1 and practice.hints == 0
assert "debug or internal" in practice.fix() and "debug or internal" in practice.fix(1)
for index in range(1, 5):
    assert practice.answer(lab.flag_text(index).upper()).startswith("Correct!")
assert practice.level == 5 and "finished every task" in practice.task() and "finished every task" in practice.answer("x")
assert "Starting again" in practice.restart() and practice.level == 0 and saved[-1] == 0

# ---- it stops
port = practice.server.server_address[1]
assert "closed" in practice.stop() and not practice.running
time.sleep(0.5)
try:
    get("/", host=f"127.0.0.1:{port}", port=port)
    raise AssertionError("still answering")
except (ConnectionError, OSError):
    pass

# ---- by voice: hints and flags only while the lab is open
lab._session = None
for words in ("start the practice lab", "open the lab", "practice hacking", "launch the hacking lab"):
    got = tools.quick_reply(words)
    assert got and got[1] == [{"type": "lab", "do": "start"}], (words, got)
for words in ("give me a hint", "the flag is amber falcon river", "what's the task", "explain the fix", "i'm stuck", "start over"):
    got = tools.quick_reply(words)
    assert not got or got[1][0]["type"] != "lab", (words, got)                           # nothing happens while the lab is closed
assert tools.quick_reply("stop the practice lab")[1] == [{"type": "lab", "do": "stop"}]
spoken = tools.run_actions([{"type": "lab", "do": "start"}], reminders)[0][0]
assert "practice lab is open" in spoken and lab.active()
for words, do in (("give me a hint", "hint"), ("what's the task", "task"), ("next task", "task"), ("explain the fix", "fix"),
                  ("start over", "restart"), ("restart the lab", "restart")):
    got = tools.quick_reply(words)
    assert got and got[1][0]["type"] == "lab" and got[1][0]["do"] == do, (words, got)
got = tools.quick_reply("The flag is amber falcon river.")
assert got and got[1][0] == {"type": "lab", "do": "flag", "text": "amber falcon river"}, got
assert "Correct!" in tools.run_actions(got[1], reminders)[0][0]
assert store.read_json(config.DATA_DIR / "lab.json", dict) == {"level": 1}
assert "closed" in tools.run_actions([{"type": "lab", "do": "stop"}], reminders)[0][0] and not lab.active()

# ---- the AI and the phone may not start it
for do in ("start", "stop", "hint", "flag"):
    action = {"type": "lab", "do": do, "text": "x"}
    assert not brain.allowed(action) and not brain.from_phone(action)
print("practice lab: all good")

# ---- the whole way through Turtle's brain, as you would say it
store.write_json(config.DATA_DIR / "lab.json", {})                       # start from the first task
lab._session = None
thinker = brain.Brain(reminders)
thinker.ask = lambda *args, **kwargs: {"say": "AI", "actions": []}
said = thinker.handle("Start the practice lab")[0]
assert "practice lab is open" in said and "Task 1 of 5" in said, said
assert thinker.handle("Give me a hint")[0].startswith("In Chrome")
assert thinker.handle("The flag is cobalt maple harbor")[0] == "That is not the flag. Say, give me a hint, if you are stuck."
assert thinker.handle("The flag is amber falcon river")[0].startswith("Correct!")
assert "Task 3 of 5" not in thinker.handle("What's the task")[0] and "Task 2 of 5" in thinker.handle("What's the task")[0]
assert "closed" in thinker.handle("Stop the practice lab")[0] and not lab.active()
assert thinker.handle("Give me a hint")[0] == "AI"                         # closed again: an ordinary question
lab._session = None
print("practice lab through the brain: all good")
