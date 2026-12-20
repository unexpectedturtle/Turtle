"""The laptop and network checks, with made-up answers from Windows."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import brain
import pcsec
import tools

action = lambda text: (tools.quick_reply(text) or ("", [{}]))[1][0]
for words, what in (("is my laptop safe?", "safe"), ("check my laptop for vulnerabilities", "vulnerabilities"),
                    ("check the wi-fi networks near me", "wifi"), ("what devices are on my network", "devices")):
    assert action(words) == {"type": "pccheck", "what": what}, (words, action(words))
for words in ("how is my laptop doing", "open wifi settings", "is my password safe"):
    assert action(words).get("type") != "pccheck", words
assert not brain.allowed({"type": "pccheck", "what": "devices"})

say, text, _ = pcsec.safety({"firewall": [{"name": "Public", "on": "False"}], "antivirus": [{"name": "Defender", "state": 397568}],
                             "updated": "2000-01-01", "startup": ["OneDrive"]})
assert "firewall is off for Public" in say and "antivirus" not in say and "days ago" in say, say
say = pcsec.safety({"firewall": [{"name": "Public", "on": "True"}], "antivirus": [{"name": "Old", "state": 393232}],
                    "updated": "", "startup": []})[0]
assert "no antivirus" in say, say
assert "couldn't read the firewall" in pcsec.safety({})[0]

found = pcsec.known_products([("Python 3.13.7 (64-bit)", "3.13.7150.0"), ("7-Zip 24.08 (x64)", "24.08"),
                              ("Some Game", "1.0"), ("Git", "2.47.0.2")])
assert found == [{"product": "Python", "version": "3.13.7"}, {"product": "7-Zip", "version": "24.08"},
                 {"product": "Git", "version": "2.47.0"}], found

out = """
SSID 1 : Home
    Authentication          : WPA2-Personal
         Signal             : 80%
SSID 2 : Cafe
    Authentication          : Open
         Signal             : 40%
"""
say, text, data = pcsec.wifi(out)
assert "2 Wi-Fi networks" in say and "1 is open or old" in say and data["networks"][0]["name"] == "Home"
assert "Location" in pcsec.wifi("Network shell commands need location permission")[0]

rows = [{"ip": "192.168.1.1", "mac": "aa-bb-cc-dd-ee-ff"}, {"ip": "192.168.1.255", "mac": "FF-FF-FF-FF-FF-FF"},
        {"ip": "224.0.0.22", "mac": "01-00-5E-00-00-16"}]
pcsec._powershell = lambda script: rows
pcsec.socket.gethostbyaddr = lambda ip: ("router", [], [])
assert [d["ip"] for d in pcsec.neighbours()] == ["192.168.1.1"]

pcsec.network_is_private = lambda: False
assert "public" in pcsec.run("devices")

turtle = brain.Brain(tools.Reminders())
assert "public" in turtle.handle("what devices are on my network")[0] and turtle.pending is None
pcsec.network_is_private = lambda: True
assert turtle.handle("what devices are on my network")[0] == "Is this your own home network?"
pcsec.network_is_private = lambda: False                              # moved to a public network meanwhile
assert "public" in turtle.handle("yes")[0] and turtle.private
assert "2 days ago" not in pcsec.vulnerabilities([], [], [], "")[0]
print("Laptop checks: all good")
