"""The laptop check never says "fine" about something it could not read, and tells what it left out."""
import isolate  # noqa: F401  (first: throwaway data folder)
import datetime as dt

import pcsec

good = {"firewall": [{"name": "Private", "on": "True"}], "antivirus": [{"name": "Defender", "state": 397568}], "updated": dt.date.today().isoformat(), "startup": []}
assert "updates are recent" in pcsec.safety(good)[0]
said = pcsec.safety({**good, "updated": ""})[0]
assert "recent" not in said and "couldn't read when Windows was last updated" in said, said
said = pcsec.safety({})[0]                                    # Windows gave no answer at all
assert "couldn't read" in said and "no antivirus" not in said and "0 programs" not in said, said

# Windows in another language names the lines differently
english = "SSID 1 : Home\n    Authentication : WPA2-Personal\n    Signal : 80%\nSSID 2 : Cafe\n    Authentication : Open\n    Signal : 40%\n"
assert "1 is open or old" in pcsec.wifi(english)[0]
said = pcsec.wifi(english.replace("Authentication", "Godkjenning"))[0]
assert "All of them are protected" not in said and "couldn't read" in said, said
assert "All of them are protected" in pcsec.wifi(english.split("SSID 2")[0])[0]

# the database of weaknesses
fine, unknown, silent = ({"product": "Git", "version": "2.1", "total": 0, "worst": []}, {"product": "VLC", "version": "3.0", "error": "the database doesn't know this version"},
                         {"product": "PuTTY", "version": "0.7", "error": "the database didn't answer"})
assert "no listed weaknesses" in pcsec.vulnerabilities([], [], [fine])[0]
said = pcsec.vulnerabilities([], [], [fine, unknown])[0]
assert "couldn't reach" not in said and "VLC" in said, said
said = pcsec.vulnerabilities([], [], [fine, silent])[0]
assert "didn't answer about PuTTY" in said, said
assert "couldn't reach the weakness database" in pcsec.vulnerabilities([], [], [silent])[0]
said, text, _ = pcsec.vulnerabilities([("7-Zip", "24.1"), ("Git", "2.1"), ("VLC media player", "3.0")], [], [fine])
assert "7-Zip" in text.split("INSTALLED")[0] and "2 programs were not looked up" in said, (said, text)
print("honest checks: ok")
