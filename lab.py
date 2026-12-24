"""
lab.py - the practice lab: a deliberately weak website that runs only on this laptop.

Turtle gives you a task, hints, and explains how to fix each weakness. It is for learning how
attacks work so you can defend against them: the website is fake, holds no real data, and cannot be
reached from any other computer.

Safety rules (the tests check each one):
  * it listens on 127.0.0.1 only, never on the network;
  * it answers only when the page was asked for by the address 127.0.0.1 or localhost (so a web page
    on the internet cannot talk to it through your browser);
  * it has no access to your files: the "database" is a throwaway one in memory;
  * it stops when you say so, and when Turtle closes.
"""

import html
import http.server
import re
import socketserver
import sqlite3
import threading
import urllib.parse

import config
import store

PORT = 8765

LEVELS = [
    {"title": "Secrets in the headers",
     "task": "Every reply from this site carries a header that should never be there. Open the site, look at the "
             "reply headers in your browser's developer tools, and tell me the flag.",
     "hints": ["In Chrome press F12, open the Network tab, reload, and click the first request.",
               "Look at the response headers. One of them starts with X dash Debug."],
     "flag": "amber falcon river",
     "fix": "Never send debug or internal headers to visitors. Turn debug mode off in production, and add the "
            "real security headers instead: Content-Security-Policy, X-Content-Type-Options and X-Frame-Options."},
    {"title": "A file nobody meant to show",
     "task": "The site's robots dot txt file tells search engines what to skip, but it also tells everyone where "
             "something private is. Find the flag.",
     "hints": ["Open slash robots dot txt on the lab address.", "Visit the folder it asks robots not to open."],
     "flag": "cobalt maple harbor",
     "fix": "Hiding is not protecting. A robots file is public, so listing a private folder in it points attackers "
            "straight to it. Put real access control (a login) on private files, or do not put them on the web server."},
    {"title": "The page repeats what you type",
     "task": "The search page prints your search words back without cleaning them. Make it carry a script tag, "
             "for example by searching for a script tag, and the lab will show the flag.",
     "hints": ["Use the address slash search question mark q equals something.",
               "Search for the text less-than script greater-than alert one less-than slash script greater-than."],
     "flag": "violet ember glacier",
     "fix": "This is cross-site scripting. Always escape what users type before putting it into a page, so a tag "
            "shows as plain text, and add a Content-Security-Policy header as a second layer."},
    {"title": "The login that trusts you",
     "task": "The login builds its database question by gluing your words into it. Log in as admin without knowing "
             "the password, and the page will show the flag.",
     "hints": ["Use slash login question mark user equals admin and password equals something.",
               "A quote ends the text in the database question. Then add: space or space 1 equals 1 and two dashes."],
     "flag": "saffron comet lantern",
     "fix": "This is SQL injection. Never glue user input into a database question. Use parameters (question marks) "
            "so the input is always treated as plain data, never as part of the command."},
    {"title": "The password everybody tries first",
     "task": "The admin page at slash admin is protected by a password. Think of the most common one and get "
             "the flag.",
     "hints": ["The user name is admin.", "Use slash admin question mark user equals admin and pass equals the "
               "most common password in the world: it is a word for something you open with a key."],
     "flag": "indigo otter meadow",
     "fix": "Weak and default passwords are the most common way in. Use long unique passwords from a password "
            "manager, lock the account after a few wrong tries, and turn on two-step verification."},
]

DEBUG_HEADER = "X-Debug-Flag"
# A script on the page may run: that is the lesson. But a link from a stranger could hold one too, so it reaches nothing else on this laptop (the offline AI, for example).
RULES = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'"
ROBOTS = "User-agent: *\nDisallow: /private-backup/\n"


def flag_text(level: int) -> str:
    return LEVELS[level]["flag"]


def normal(words: str) -> str:
    """What was typed or said, reduced to letters and numbers: 'Amber, Falcon-River!' -> 'amberfalconriver'."""
    return re.sub(r"[^a-z0-9]", "", words.lower())


# ------------------------------------------------------------------ the weak website
class Site(http.server.BaseHTTPRequestHandler):
    server_version = "PracticeLab"
    protocol_version = "HTTP/1.0"

    def log_message(self, *args):                        # nothing is written anywhere
        pass

    def _send(self, status, body, kind="text/html; charset=utf-8", extra=()):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", RULES)
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _local(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        if (self.headers.get("Sec-Fetch-Site") or "none").lower() not in ("none", "same-origin"):           # another website sent your browser here
            return False
        return re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d{1,5})?", host) is not None

    def do_GET(self):
        if not self._local():                           # a web page on the internet pointed at this address
            return self._send(403, "Not here.", "text/plain")
        parts = urllib.parse.urlsplit(self.path)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(parts.query, keep_blank_values=True).items()}
        path = parts.path
        if path == "/":
            return self._send(200, PAGE.format(body="<h1>Practice Lab</h1><p>A deliberately weak website, on this "
                                               "laptop only. <a href='/search?q='>Search</a> | <a href='/login'>Log in</a></p>"),
                              extra=[(DEBUG_HEADER, flag_text(0))])
        if path == "/robots.txt":
            return self._send(200, ROBOTS, "text/plain", [(DEBUG_HEADER, flag_text(0))])
        if path.rstrip("/") == "/private-backup":
            return self._send(200, PAGE.format(body=f"<h1>Backups</h1><p>Flag: {flag_text(1)}</p>"))
        if path == "/search":
            words = query.get("q", "")
            body = f"<h1>Search</h1><p>You searched for: {words}</p>"         # NOT escaped: this is the weakness
            if re.search(r"<\s*script", words, re.I):
                body += f"<p><b>The script would have run. Flag: {flag_text(2)}</b></p>"
            return self._send(200, PAGE.format(body=body), extra=[(DEBUG_HEADER, flag_text(0))])
        if path == "/login":
            user, password = query.get("user", ""), query.get("password", "")
            if not user:
                return self._send(200, PAGE.format(body="<h1>Log in</h1><p>Use /login?user=NAME&password=SECRET</p>"))
            question = f"SELECT name FROM users WHERE name = '{user}' AND password = '{password}'"   # NOT safe
            try:
                row = self.server.database.execute(question).fetchone()
            except sqlite3.Error as error:
                return self._send(500, PAGE.format(body=f"<p>Database error: {html.escape(str(error))}</p>"))
            if row:
                return self._send(200, PAGE.format(body=f"<h1>Welcome, {html.escape(row[0])}</h1><p>Flag: {flag_text(3)}</p>"))
            return self._send(401, PAGE.format(body="<p>Wrong user or password.</p>"))
        if path == "/admin":
            if query.get("user") == "admin" and query.get("pass") == "password":
                return self._send(200, PAGE.format(body=f"<h1>Admin</h1><p>Flag: {flag_text(4)}</p>"))
            return self._send(401, PAGE.format(body="<h1>Admin</h1><p>Use /admin?user=NAME&pass=SECRET</p>"))
        return self._send(404, PAGE.format(body="<p>Nothing here.</p>"))

    do_HEAD = do_GET

    def do_POST(self):
        self._send(405, "No.", "text/plain")


PAGE = "<!doctype html><meta charset='utf-8'><title>Practice Lab</title><body style='font-family:sans-serif'>{body}</body>"


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = False


def _database():
    database = sqlite3.connect(":memory:", check_same_thread=False)
    database.execute("CREATE TABLE users (name TEXT, password TEXT)")
    database.execute("INSERT INTO users VALUES ('admin', ?)", ("long-random-password-nobody-guesses-7f3a9",))
    database.execute("INSERT INTO users VALUES ('guest', 'guest')")
    return database


# ------------------------------------------------------------------ the lesson
class Lab:
    """One practice session. Say "start the practice lab" to begin; it remembers how far you got in data/lab.json."""

    def __init__(self, progress=None, save=lambda level: None):
        self.server = None
        self.level = progress or 0
        self.hints = 0
        self.save = save

    # -------------------------------------------------------- the website
    @property
    def running(self) -> bool:
        return self.server is not None

    @property
    def address(self) -> str:
        return f"127.0.0.1:{self.server.server_address[1]}" if self.server else ""

    def start(self, port=PORT) -> str:
        if self.server:
            return f"The lab is already open at {self.address}. {self.task()}"
        for attempt in (port, 0):                       # the usual port, or any free one
            try:
                self.server = Server(("127.0.0.1", attempt), Site)
                break
            except OSError:
                continue
        if not self.server:
            return "I couldn't open the practice lab."
        self.server.database = _database()
        threading.Thread(target=self.server.serve_forever, daemon=True, name="practice-lab").start()
        return (f"The practice lab is open at http colon slash slash {self.address}, on this laptop only. "
                + self.task())

    def stop(self) -> str:
        if not self.server:
            return "The practice lab is not running."
        server, self.server = self.server, None
        threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()
        return "The practice lab is closed."

    # -------------------------------------------------------- the lessons
    def task(self) -> str:
        if self.level >= len(LEVELS):
            return "You finished every task. Well done, you now know five common weaknesses and how to fix them."
        step = LEVELS[self.level]
        return f"Task {self.level + 1} of {len(LEVELS)}, {step['title']}. {step['task']}"

    def hint(self) -> str:
        if self.level >= len(LEVELS):
            return "There is nothing left to find. Say, start over, to practise again."
        hints = LEVELS[self.level]["hints"]
        said = hints[min(self.hints, len(hints) - 1)]
        self.hints += 1
        return said + ("" if self.hints < len(hints) else " That was my last hint.")

    def fix(self, number=None) -> str:
        index = self.level - 1 if number is None else number - 1
        if not 0 <= index < len(LEVELS) or index >= self.level:
            return "I explain the fix after you find the flag. Say, give me a hint, if you are stuck."
        return LEVELS[index]["fix"]

    def answer(self, words: str) -> str:
        if self.level >= len(LEVELS):
            return self.task()
        if normal(flag_text(self.level)) in normal(words):
            done = self.level
            self.level += 1
            self.hints = 0
            self.save(self.level)
            return f"Correct! {LEVELS[done]['fix']} {self.task()}"
        return "That is not the flag. Say, give me a hint, if you are stuck."

    def restart(self) -> str:
        self.level, self.hints = 0, 0
        self.save(0)
        return "Starting again. " + self.task()


_session = None


def session() -> Lab:
    """The one lab session of this Turtle. It remembers your level in data/lab.json."""
    global _session
    if _session is None:
        path = config.DATA_DIR / "lab.json"
        level = store.read_json(path, dict).get("level", 0)
        _session = Lab(level if isinstance(level, int) and level >= 0 else 0, lambda value: store.write_json(path, {"level": value}))
    return _session


def active() -> bool:
    return _session is not None and _session.running

