"""The website check, against a practice site on this laptop only, and the permission question."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import http.server
import json
import threading
import time

import brain
import config
import tools
import webcheck

webcheck.PAUSE = webcheck.NVD_PAUSE = 0
asked = []


class Database:                          # stands in for the NVD: no test goes on the internet
    status_code = 200

    def raise_for_status(self):
        pass

    def __init__(self, product):
        self.product = product

    def json(self):
        def entry(name, criteria, vulnerable):
            return {"cve": {"id": name, "metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": 7.5}}]},
                            "descriptions": [{"lang": "en", "value": "Practice."}],
                            "configurations": [{"nodes": [{"cpeMatch": [{"criteria": criteria, "vulnerable": vulnerable}]}]}]}}
        return {"totalResults": 3, "vulnerabilities": [
            entry("CVE-0000-1", self.product, True),
            entry("CVE-0000-2", self.product, False),                        # only runs on it
            entry("CVE-0000-3", "cpe:2.3:a:other:thing:1:*:*:*:*:*:*:*", True)]}


def fake_get(url, params, timeout):
    asked.append(params["cpeName"])
    return Database(params["cpeName"])


webcheck.requests.get = fake_get


class Site(http.server.BaseHTTPRequestHandler):
    visits = []
    server_version, sys_version = "nginx/1.18.0", ""

    def do_GET(self):
        Site.visits.append(self.path)
        if self.path == "/":
            self.send_response(302)
            self.send_header("Location", "/home")
        elif self.path == "/away":
            self.send_response(302)
            self.send_header("Location", "http://example.org/")
        else:
            self.send_response(200)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Set-Cookie", "session=SECRETVALUE; HttpOnly")
        self.end_headers()
        if self.path == "/home":
            self.wfile.write(b'<meta name="generator" content="WordPress 6.2"><script src="/jquery-3.4.1.min.js"></script>')

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_address[1]

report = webcheck.inspect("127.0.0.1", port, scheme="http")
assert Site.visits == ["/", "/home"], Site.visits                        # the front page only: no looking around
status = {c["check"]: c["status"] for c in report["controls"]}
assert status["X-Content-Type-Options"] == "ok" and status["Clickjacking protection"] == "ok"
assert status["Content-Security-Policy"] == status["HSTS"] == status["Referrer-Policy"] == status["Cookie session"] == "missing"
assert "SECRETVALUE" not in json.dumps(report)                           # cookie values are never kept
built = {t["product"]: t["version"] for t in report["technologies"]}
assert built["nginx"] == "1.18.0" and built["WordPress"] == "6.2" and built["jQuery"] == "3.4.1", built
report["candidates"] = webcheck.look_up(report["technologies"])
assert asked[0] == "cpe:2.3:a:f5:nginx:1.18.0:*:*:*:*:*:*:*" and len(asked) == 3
assert "nginx 1.18.0 (the server says so)" in webcheck.summary(report)
assert [c["total"] for c in report["candidates"]] == [1, 1, 1] and "CVE-0000-2" not in webcheck.as_text(report)
assert "CVE-0000-1" in webcheck.as_text(report) and "proves nothing" in webcheck.summary(report)

hops = webcheck.follow("http", "127.0.0.1", port)[0]
assert hops[-1]["status"] == 200
webcheck.fetch_real = webcheck.fetch
webcheck.fetch = lambda scheme, host, p, path="/", verify=True: webcheck.fetch_real(scheme, host, p, "/away", verify)
assert webcheck.follow("http", "127.0.0.1", port)[0][-1]["status"] == "another site: not followed"
webcheck.fetch = webcheck.fetch_real
assert webcheck.same_site("www.example.com", "example.com") and not webcheck.same_site("example.com", "badexample.com")

# ---------------------------------------------------------------- what you say
action = lambda text: (tools.quick_reply(text) or ("", [{}]))[1][0]
for words in ("check the security of example dot com", "Hey Turtle, check the security of my site example.com.",
              "scan my website example.com", "do a security check of example.com"):
    assert action(words).get("url") == "example.com", words
for words in ("check the security of my laptop", "is example.com a good site", "check my mail"):
    assert action(words).get("type") != "webcheck", words
assert not brain.allowed({"type": "webcheck", "url": "example.com"})      # the AI can never start one

# ---------------------------------------------------------------- permission first
runs = []
webcheck.run = lambda address, said, show=None: runs.append((address, said)) or "Checked."
turtle = brain.Brain(tools.Reminders())
assert "permission" in turtle.handle("check the security of example.com")[0] and not runs
assert turtle.handle("no")[0] == "Okay, I won't check it." and not runs
turtle.handle("check the security of example.com")
turtle.handle("what is 2 plus 2")                                          # something else: the question is dropped
assert turtle.pending is None
turtle.handle("check the security of example.com")
assert turtle.handle("yes, I have permission")[0] == "Checked." and runs == [("example.com", "yes, I have permission")]
turtle.handle("check the security of example.com")
for said, counts in (("Um, yes.", True), ("yes pls", True), ("Yes, Turtle.", True), ("um, no", False), ("no thanks", False), ("ok", None), ("yes, no wait", None),
                     ("yes but it is not mine", None), ("yes it is my friend's", None), ("maybe", None), ("I don't have permission", None), ("yes I do not", None)):
    ran = []
    turtle.pending = (time.time(), lambda text, show: ran.append(text) or "Checked.")
    answer = turtle._permission_answer(said, None)
    assert answer == {True: "Checked.", False: "Okay, I won't check it.", None: None}[counts] and bool(ran) == (counts is True) and turtle.pending is None, (said, answer)
turtle.handle("check the security of example.com")
turtle.pending = (turtle.pending[0] - 600, turtle.pending[1])             # ten minutes later, "yes" means nothing
assert turtle._permission_answer("yes", None) is None and len(runs) == 1

webcheck.record("example.com", "yes")
assert "example.com" in (config.DATA_DIR / "webcheck_record.txt").read_text(encoding="utf-8")
saved = webcheck.save(report, "web-test", "text")
assert json.loads(saved.with_suffix(".json").read_text(encoding="utf-8"))["schema_version"] == 1
server.shutdown()
# a site that sends nonsense: the check goes on with what there is
real_fetch, webcheck.PAUSE = webcheck.fetch, 0
for location in ("http://[bad", "https://example.com:99999/", "https://example.com:abc/", "/caf\u00e9 menu"):
    asked = []

    def nonsense(scheme, host, port, path="/", verify=True):
        path.encode("ascii")                                                 # http.client can't send anything else
        assert " " not in path
        asked.append(path)
        return 301 if path == "/" else 200, [("location", location), ("strict-transport-security", "max-age=" + "9" * 5000)], "", {}

    webcheck.fetch = nonsense
    report = webcheck.inspect("example.com")
    assert report["controls"][0]["status"] == "ok" and report["https"]["status"] in (200, 301), (location, report)
    assert ("menu" in location) == ("/caf%C3%A9%20menu" in asked), asked
webcheck.fetch = real_fetch
print("Website check: all good")
