"""The Pomodoro method: focus and break rounds, stopping, and a laptop that slept."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import time

import tools
from store import read_json
import config

reminders = tools.Reminders()
action = lambda text: (tools.quick_reply(text) or ("", [None]))[1][0]

assert action("start pomodoro") == {"type": "pomodoro", "minutes": 25}
assert action("start a 50 minute pomodoro timer")["minutes"] == 50
assert action("start a focus session") == {"type": "focus", "minutes": 25}
assert tools.run_actions([action("start pomodoro")], reminders)[0][0].startswith("Pomodoro started")


def finish_now():
    """Make the running timer end, and give back what Turtle says."""
    for item in reminders.items:
        item["due"] = time.time() - 1
    return [r["text"] for r in reminders.pop_due()]


said = []
while reminders.items:
    said += finish_now()
    assert len(reminders.items) <= 1
assert len(said) == 8, said                                  # 4 rounds and 4 breaks, then it ends
assert "5 minute break" in said[0] and "15 minute long break" in said[6] and "finished" in said[7], said
assert read_json(config.DATA_DIR / "focus_log.json", dict) and sum(read_json(config.DATA_DIR / "focus_log.json", dict).values()) == 100

tools.run_actions([action("start pomodoro")], reminders)
assert "round 1 of 4" in tools.run_actions([action("how long is left")], reminders)[0][0]
for words in ("stop the pomodoro", "stop the focus session", "cancel my timer"):
    tools.run_actions([action("start pomodoro")], reminders)
    tools.run_actions([action(words)], reminders)
    assert not reminders.items, (words, reminders.items)

tools.run_actions([action("start pomodoro")], reminders)
tools.run_actions([action("start a focus session")], reminders)
assert len(reminders.items) == 1 and "pomodoro" not in reminders.items[0]

tools.run_actions([action("start pomodoro")], reminders)
reminders.items[0]["due"] = time.time() - 3 * 3600            # asleep for hours
assert "stopped while the laptop was away" in reminders.pop_due()[0]["text"] and not reminders.items
print("Pomodoro: all good")

# "how long did I focus this week"
import tools as _t, store as _s, config as _c, datetime as _dt
_s.write_json(_c.DATA_DIR / "focus_log.json", {})
assert "No finished focus time" in _t.run_actions([{"type": "focus_week"}], _t.Reminders())[0][0]
_t.log_focus(25); _t.log_focus(50)
_log = _s.read_json(_c.DATA_DIR / "focus_log.json", dict)
_log[(_dt.date.today() - _dt.timedelta(days=3)).isoformat()] = 60
_log[(_dt.date.today() - _dt.timedelta(days=9)).isoformat()] = 500            # too old
_s.write_json(_c.DATA_DIR / "focus_log.json", _log)
for _words in ("how long did I focus this week", "how long did I study today", "focus time"):
    _said = _t.quick_reply(_words, remote=True)
    assert _said and _said[1] == [{"type": "focus_week"}], (_words, _said)
assert _t.run_actions([{"type": "focus_week"}], _t.Reminders())[0] == ["You focused 2 hours and 15 minutes in the last 7 days, 1 hour and 15 minutes today."]
print("focus summary: ok")
