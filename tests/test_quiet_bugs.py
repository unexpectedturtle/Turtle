"""tests/test_quiet_bugs.py - mistakes that were found by trying odd input: dates, midnight, quiz answers, copied text, damaged files."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import datetime as dt
import json

import agenda
import brain
import clip
import config
import dashboard
import spoken
import study
import tools

thinker = brain.Brain(tools.Reminders())
thinker.ask = lambda *a, **k: {"say": "AI", "actions": []}
tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()


def saved(words):
    agenda._save([])
    said = thinker.handle(words)[0]
    return said, [(e["text"], e["date"], e["time"]) for e in agenda.events()]


# a date that doesn't exist is never today
for words in ("I have a dentist appointment on 30 February at 3 pm", "I have a dentist appointment on June 31 at 3 pm"):
    said, there = saved(words)
    assert not there and "exist" in said, (words, said, there)
leap = agenda.date_in("on february 29")[0]
assert leap and (leap.month, leap.day) == (2, 29) and leap >= dt.date.today()

# midnight
for words in ("I have a party tonight at 12", "I have a call tonight at midnight"):
    said, there = saved(words)
    assert [e[1:] for e in there] == [(tomorrow, "00:00")], (words, said, there)
assert agenda.when_in("lunch tomorrow at 12")[:2] == (dt.date.today() + dt.timedelta(days=1), "12:00")
assert agenda.when_in("party tomorrow night at 12")[:2] == (dt.date.today() + dt.timedelta(days=2), "00:00")
assert agenda.when_in("party tomorrow at 8 in the evening")[1] == "20:00"

assert agenda.when_in("meeting about the night shift tomorrow at 12")[:2] == (dt.date.today() + dt.timedelta(days=1), "12:00")
said, there = saved("I have a dentist appointment on Friday June 31 at 3 pm")
assert not there and "exist" in said, (said, there)

assert agenda.when_in("party on december 31 night at 12")[1] == "00:00" and agenda.when_in("call tomorrow at 12 in the night")[1] == "00:00"

# two on the same day: not "which day"
agenda._save([{"text": "Meeting with Anna", "date": tomorrow, "time": "10:00", "warn": 0}, {"text": "Meeting with Tom", "date": tomorrow, "time": "15:00", "warn": 0}])
assert "which one" in thinker.handle("cancel my meeting tomorrow")[0]

# a calendar that somebody changed by hand
(config.DATA_DIR / "calendar.json").write_text(json.dumps([{"text": "a", "date": tomorrow, "time": "15"}, {"text": "b", "date": tomorrow, "time": "15:00+04:00"},
                                                           {"text": "c", "date": tomorrow, "time": 15}, {"text": "good", "date": tomorrow, "time": "09:30"}]), "utf-8")
assert [e["text"] for e in agenda.events()] == ["good"]
assert [dashboard._number(v) for v in ("a lot", None, 25, 2.5, float("nan"), float("inf"), -3, [])] == [0, 0, 25, 2, 0, 0, 0, 0]

# the quiz
for said, answer in (("C", "C++"), ("C", "C#"), ("c plus plus", "C"), ("5", "-5"), ("minus 5", "5"), ("positive feedback", "negative feedback"), ("feedback", "negative feedback")):
    assert not study.same(said, answer), (said, answer)
for said, answer in (("C plus plus", "C++"), ("C++", "C++"), ("C sharp", "C#"), ("minus five", "-5"), ("it's -5", "-5"), ("five", "5"), ("TCP/IP", "TCP IP"), ("three-way handshake", "three way handshake"),
                     ("x-s-s", "XSS"), ("1,000", "1000"), ("1939-1945", "1939 1945")):
    assert study.same(said, answer), (said, answer, study._plain(said), study._plain(answer))

# copied and spoken text
assert "5 times 3 = 15" in clip.for_reading("5 * 3 = 15") and "times" not in clip.for_reading("SELECT * FROM users") and "*" not in clip.for_reading("**bold** and *thin*")
assert clip.for_reading("See https://example.com/a. Then go on.") == "See a link. Then go on."
clean = spoken.clean_for_speech
assert "b and c" in clean("a<b and c>d"), clean("a<b and c>d")
assert clean("Look at https://example.com/a. Then <b>go</b> on.").startswith("Look at. Then go on"), clean("Look at https://example.com/a. Then <b>go</b> on.")
assert "href" not in clean('A <a href="https://x.com">word</a> here')

# the clock was set back: nothing from the future was missed
import time
import missed
missed._file().write_text(json.dumps([{"text": "old", "at": time.time() - 60}, {"text": "future", "at": time.time() + 9000}]), "utf-8")
assert "old" in missed.describe() and "future" not in missed.describe()
print("quiet bugs ok")
