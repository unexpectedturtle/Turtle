"""The microphone (unplugged, changed, full), and the laptop and website checks, with pretend answers from Windows and the internet."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import http.client
import json
import ssl
import types

import numpy as np

import audio
import config
import pcsec
import webcheck

# ------------------------------------------------------------------ the microphone
opened, restarted = [], []


class Stream:
    gone = ()

    def __init__(self, device=None, callback=None, **kwargs):
        if device in Stream.gone:
            raise OSError("no such device")
        self.device, self.callback, self.state = device, callback, "new"
        opened.append(self)

    def start(self): self.state = "on"
    def stop(self): self.state = "off"
    def close(self): self.state = "closed"


audio.sd = types.SimpleNamespace(InputStream=Stream, _terminate=lambda: restarted.append("end"), _initialize=lambda: restarted.append("begin"))
mic = audio.Microphone(device=3)
mic.start()
assert opened[-1].device == 3 and opened[-1].state == "on" and mic.read(timeout=0.01) is None
sound = np.full((config.FRAME_SAMPLES, 1), 7, np.int16)
opened[-1].callback(sound, 1280, None, None)
sound[:] = 9                                                 # Windows uses the same memory again: Turtle must have its own copy
assert mic.last_sound > 0 and mic.read(timeout=0.1)[0] == 7
mic.last_sound = 0
opened[-1].callback(np.zeros((1280, 1), np.int16), 1280, None, None)
assert mic.last_sound == 0                                   # only zeros is a muted microphone
mic.clear()
for number in range(520):                                    # nobody listens for a while: the oldest sound goes, the newest stays
    opened[-1].callback(np.full((1280, 1), number, np.int16), 1280, None, None)
assert mic.frames.qsize() == 500 and mic.read()[0] == 20
mic.clear()
assert mic.frames.empty()
Stream.gone = (3,)                                           # the headset was unplugged: Windows' own microphone takes over
first = opened[-1]
mic.restart()
assert first.state == "closed" and restarted == ["end", "begin"] and opened[-1].device is None and opened[-1].state == "on"
first_stop = opened[-1]
first_stop.stop = lambda: 1 / 0                              # it is already gone
mic.restart()
assert opened[-1] is not first_stop
Stream.gone = (3, None)
for action in (mic.restart, audio.Microphone().start):       # no microphone at all: says so, and can try again later
    try:
        action()
    except OSError:
        continue
    raise AssertionError("should have failed")
Stream.gone = ()
mic.restart()
assert opened[-1].state == "on"
def device(name, inputs=1, hostapi=0):
    return {"name": name, "max_input_channels": inputs, "hostapi": hostapi}


audio.sd.default = types.SimpleNamespace(hostapi=0)          # the one you picked in Settings, after something else was plugged in: the numbers moved
config.MIC_DEVICE, config.MIC_NAME = 1, "USB mic"
for devices, number in (([device("Laptop mic"), device("USB mic")], 1), ([device("Laptop mic"), device("Headset"), device("USB mic", 0), device("USB mic", 1, 2), device("USB mic")], 4),
                        ([device("Laptop mic"), device("Headset")], None)):
    audio.sd.query_devices = lambda devices=devices: devices
    chosen = audio.Microphone()
    chosen.start()
    assert opened[-1].device == number, (devices, opened[-1].device)
config.MIC_NAME = ""                                         # saved before Turtle kept the name
audio.Microphone().start()
assert opened[-1].device == 1
config.MIC_DEVICE = None
assert audio.loudness(np.zeros(1280, np.int16)) == 0 and audio.loudness(np.full(1280, 32767, np.int16)) == 1.0

# ------------------------------------------------------------------ is my laptop safe?
today, old = dt.date.today().isoformat(), (dt.date.today() - dt.timedelta(days=90)).isoformat()
on, off_, stale = 0x61000, 0x60000, 0x61010                   # what Windows says for: on, off, on but out of date
fine = {"firewall": [{"name": "Public", "on": "True"}], "antivirus": [{"name": "Defender", "state": on}], "updated": today, "startup": ["A"]}
assert pcsec.safety(fine)[0].startswith("The firewall and antivirus are on")
for change, words in (({"firewall": [{"name": "Public", "on": "False"}]}, "firewall is off for Public"), ({"firewall": []}, "couldn't read the firewall"),
                      ({"antivirus": [{"name": "D", "state": off_}]}, "no antivirus"), ({"antivirus": {"name": "D", "state": stale}}, "no antivirus"),
                      ({"antivirus": None}, "couldn't read the antivirus"), ({"updated": old}, "90 days ago")):
    said, text, facts = pcsec.safety({**fine, **change})
    assert words in said and facts["problems"], (change, said)
assert "couldn't read" in pcsec.safety({})[0]                 # Windows gave nothing: never "all is fine"

for answer, wanted in (("[]", []), ("", None), ("oops", None), ('{"a": 1}', {"a": 1})):
    pcsec._run = lambda args, timeout=60: answer
    assert pcsec._powershell("x") == wanted
answers = {}
pcsec._powershell = lambda script: next(value for key, value in answers.items() if key in script)
answers["Get-NetConnectionProfile"] = "Private"
assert pcsec.network_is_private()
for value in (["Private", "Public"], "Public", None, []):
    answers["Get-NetConnectionProfile"] = value
    assert not pcsec.network_is_private(), value
    assert pcsec.run("devices") == pcsec.PUBLIC               # a café network is never listed
answers["Get-NetConnectionProfile"] = ["Private"]
answers["Get-NetNeighbor"] = [{"ip": "192.168.1.20", "mac": "aa-bb-cc-dd-ee-02"}, {"ip": "192.168.1.3", "mac": "aa-bb-cc-dd-ee-01"},
                              {"ip": "192.168.1.255", "mac": "ff-ff-ff-ff-ff-ff"}, {"ip": "224.0.0.22", "mac": "01-00-5e-00-00-16"},
                              {"ip": "192.168.1.9", "mac": ""}, {"ip": None, "mac": None}]


def no_name(ip):
    raise OSError("no name")


pcsec.socket = types.SimpleNamespace(gethostbyaddr=no_name)
assert [d["ip"] for d in pcsec.neighbours()] == ["192.168.1.3", "192.168.1.20"]
shown = []
assert "2 devices" in pcsec.run("devices", show=lambda title, text: shown.append(text)) and "192.168.1.20" in shown[0]
answers["Get-NetTCPConnection"] = [{"port": 445, "program": "System"}, {"port": 445, "program": "System"}, {"port": 80, "program": ""}]
assert pcsec.open_ports() == [(80, ""), (445, "System")]
answers["Get-NetTCPConnection"] = None
assert pcsec.open_ports() is None                         # no answer is not "no open ports"

pcsec.installed_programs = lambda: [("7-Zip 24.09 (x64)", "24.09"), ("Git", "2.47.1.2"), ("Python 3.13.7 (64-bit)", "3.13.7150.0"), ("Python 3.9.1 (64-bit)", "3.9.1150.0")]
assert {p["product"]: p["version"] for p in pcsec.known_products(pcsec.installed_programs())} == {"7-Zip": "24.09", "Git": "2.47.1", "Python": "3.9.1"}
webcheck.look_up = lambda products, limit=3, say=None: [{"product": "7-Zip", "version": "24.09", "total": 2, "worst": [{"id": "CVE-1", "score": 7, "about": "x"}]}]
answers["Get-NetFirewallProfile"] = {"updated": today}
waiting = []
said = pcsec.run("vulnerabilities", say_now=waiting.append)
assert waiting and "7-Zip has listed weaknesses" in said and pcsec.run("format my disk") == "I can't do that check."
assert "couldn't reach" in pcsec.vulnerabilities([], [], [{"product": "Git", "version": "2", "error": "x"}])[0]        # not "none found"

wifi = "SSID 1 : Cafe\n  Authentication : Open\n  Signal : 40%\nSSID 2 :\n  Authentication : WPA2-Personal\n  Signal : 90%\n  Signal : 95%\nSSID 3 : Old\n  Authentication : WEP\n"
said, text, facts = pcsec.wifi(wifi)
assert "3 Wi-Fi networks. 2 are open or old" in said and [n["name"] for n in facts["networks"]] == ["(hidden)", "Cafe", "Old"], said
assert "Location" in pcsec.wifi("needs location permission")[0] and "Is Wi-Fi turned on" in pcsec.wifi("")[0]

# ------------------------------------------------------------------ the website check, without the internet
webcheck.time = types.SimpleNamespace(sleep=lambda seconds: None, time=__import__("time").time)
soon = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=5)).strftime("%b %d %H:%M:%S %Y GMT")


def site(https=None, http=None):
    """Each is an error, or (last address, headers, tls)."""
    def follow(kind, host, port=None, verify=True):
        answer = {"https": https, "http": http}[kind]
        if isinstance(answer, ssl.SSLCertVerificationError) and not verify:
            answer = ("https://x.example/", [], {"version": "TLSv1.1"})
        if isinstance(answer, Exception):
            raise answer
        address, headers, tls = answer
        return [{"url": address, "status": 200}], 200, headers, "", tls
    webcheck.follow = follow
    return webcheck.inspect("x.example")


down = OSError("no answer")
report = site(down, http.client.HTTPException("bad"))
assert report["error"] and webcheck.summary(report) == report["error"] and report["error"] in webcheck.as_text(report)
report = site(down, ("http://x.example/", [], {}))
assert {"HTTP does not redirect to HTTPS.", "HTTPS does not work."} <= set(report["problems"])
report = site(("https://x.example/", [], {"version": "TLSv1.3", "expires": soon}), ("https://x.example/", [], {}))
assert report["certificate_days_left"] in (4, 5) and any("runs out in" in p for p in report["problems"]) and len(report["problems"]) == 1
bad = ssl.SSLCertVerificationError(1, "self-signed")
bad.verify_message = "self-signed certificate"
report = site(bad, ("https://x.example/", [], {}))
assert any("not trusted" in p for p in report["problems"]) and any("Old encryption" in p for p in report["problems"]), report["problems"]
assert webcheck.summary(report) and webcheck.as_text(report)

# "explain the last report": the newest one, whatever the site is called, and honest about a site it couldn't reach
folder = config.DATA_DIR / "reports"
for old_report in folder.glob("web-*"):
    old_report.unlink()
assert "haven't checked" in webcheck.explain_last()


def report_file(name, content):
    (folder / f"{name}.json").write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")


ok, missing = {"check": "HSTS", "status": "ok"}, {"check": "HSTS", "status": "missing", "advice": "Add it."}
report_file("web-zebra.example-20261201-100000", {"site": "zebra.example", "controls": [ok]})
report_file("web-apple.example-20261202-100000", {"site": "apple.example", "controls": [missing]})
assert "apple.example" in webcheck.explain_last() and "1 protection was missing" in webcheck.explain_last()
report_file("web-mango.example-20261203-100000", {"site": "mango.example", "error": "I couldn't reach the site."})
assert "couldn't reach mango.example" in webcheck.explain_last() and "Nothing to fix" not in webcheck.explain_last()
report_file("web-pear.example-20261204-100000", {"site": "pear.example", "controls": [ok]})
assert "Nothing to fix" in webcheck.explain_last()
for number, damaged in enumerate(("", "[]", "null", '{"controls": null}')):
    report_file(f"web-x-2026120{5 + number}-100000", damaged)
    assert "couldn't" in webcheck.explain_last(), damaged
print("checks and microphone: ok")
