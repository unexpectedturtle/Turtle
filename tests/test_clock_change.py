"""The nights the clocks change (summer time): a timer keeps its real minutes, a daily alarm the time you asked for."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import time
import types

import agenda
import tools


def ahead_of_utc(moment) -> float:
    return dt.datetime.fromtimestamp(moment).astimezone().utcoffset().total_seconds()


def changes() -> list:
    """The next moments this laptop's clock jumps. None where people don't change their clocks."""
    start = int(time.time() // 3600 * 3600)
    return [t + 3600 for t in range(start, start + 400 * 86400, 3600) if ahead_of_utc(t) != ahead_of_utc(t + 3600)]


now = 0.0


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None): return cls.fromtimestamp(now)


class Today(dt.date):
    @classmethod
    def today(cls): return cls.fromtimestamp(now)


jumps = changes()
if not jumps:
    print("skipped: this computer's clock never changes")
    raise SystemExit(0)
for module in (tools, agenda):
    module.dt = types.SimpleNamespace(datetime=Clock, date=Today, timedelta=dt.timedelta, time=dt.time)
    module.time = types.SimpleNamespace(time=lambda: now, sleep=time.sleep)

reminders = tools.Reminders()
for jump in jumps:
    name = f"{dt.datetime.fromtimestamp(jump - 60):%d %B %H:%M}"

    # ---- a timer over the jump is neither an hour short nor an hour long
    for before in (5, 45):
        now = jump - before * 60
        for minutes in (1, 20, 59, 61, 90, 8 * 60):
            reminders.items = []
            tools.run_actions(tools.quick_reply(f"set a timer for {minutes} minutes")[1], reminders)
            waits = (reminders.items[0]["due"] - now) / 60
            assert abs(waits - minutes) < 0.02, (name, f"{before} minutes before", minutes, waits)
        said = tools.run_actions(tools.quick_reply("add 30 minutes to my timer")[1], reminders)[0]
        waits = (reminders.items[0]["due"] - now) / 60
        assert abs(waits - 8 * 60 - 30) < 0.02, (name, said, waits)

    # ---- a daily alarm rings once a day, and afterwards at its own time again
    for asked in ("07:00", "02:30", "03:30", "04:30"):
        now = jump - 30 * 3600
        reminders.items = []
        reminders.add("Wake up! It's your alarm", at=asked, repeat="daily")
        rang = []
        for _ in range(5):
            now = reminders.items[0]["due"] + 1
            assert len(reminders.pop_due()) == 1 and len(reminders.items) == 1, (name, asked, reminders.items)
            rang.append(dt.datetime.fromtimestamp(now))
        days = [r.date() for r in rang]
        assert days == [days[0] + dt.timedelta(days=i) for i in range(5)], (name, asked, rang)
        assert f"{rang[-1]:%H:%M}" == asked, (name, asked, [f"{r:%d %H:%M}" for r in rang])
        moved = tools.run_actions([{"type": "reminders", "do": "move", "kind": "alarm", "what": "", "at": "06:15"}], reminders)[0]
        now = reminders.items[0]["due"] + 1
        reminders.pop_due()
        assert f"{dt.datetime.fromtimestamp(reminders.items[0]['due']):%H:%M}" == "06:15", (name, asked, moved)

    # ---- "it starts in 15 minutes" also comes 15 minutes before something just after the jump
    now = jump - 6 * 3600
    starts = dt.datetime.fromtimestamp(jump + 5 * 60)
    agenda.add(f"Night train {name}", starts.date(), f"{starts:%H:%M}")
    event = next(e for e in agenda.events() if e["text"].startswith("Night train") and e["warn"])
    early = (agenda._start(event).timestamp() - event["warn"]) / 60
    assert abs(early - 15) < 0.02, (name, early)
    agenda._save([])
print(f"the clock changes at {', '.join(f'{dt.datetime.fromtimestamp(j - 60):%d %B %Y}' for j in jumps)}: timers and alarms are right")
