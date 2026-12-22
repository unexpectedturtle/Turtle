"""Everyday sentences with a time: every one must give the right moment, and none may need the AI."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import types

import tools

now = dt.datetime.now()


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None): return cls(*now.timetuple()[:6])


class Today(dt.date):
    @classmethod
    def today(cls): return cls(now.year, now.month, now.day)


# Turtle's clock shows whatever time is being tried
tools.dt = types.SimpleNamespace(datetime=Clock, date=Today, timedelta=dt.timedelta, time=dt.time)


def D(hour, minute=0, days=None):
    """The next time the clock says this, or that time so many days from now."""
    if days is None:
        days = 0 if (hour, minute) > (now.hour, now.minute) else 1
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0) + dt.timedelta(days=days)


def N(hour):
    """"At five", neither morning nor evening said: the next five o'clock, but by day never one in the middle of the night."""
    return D(hour + 12) if hour < 6 <= now.hour < 21 else min(D(hour), D(hour + 12))


def I(minutes):
    return now + dt.timedelta(minutes=minutes)


def times():
    return [("wake me up at 7", D(7)),
            ("wake me up at 7:30 am", D(7,30)),
            ("wake me up at half past 6", D(6,30)),
            ("wake me up tomorrow at 8", D(8,0,1)),
            ("set an alarm for 6 am", D(6)),
            ("set an alarm for 6:45", D(6,45)),
            ("set alarm at 9 pm", D(21)),
            ("set an alarm for quarter to 7", D(6,45)),
            ("set an alarm for quarter past 8 pm", D(20,15)),
            ("set an alarm for noon", D(12)),
            ("set an alarm for midnight", D(0)),
            ("remind me to stretch in 5 minutes", I(5)),
            ("remind me to stretch in five minutes", I(5)),
            ("remind me in half an hour to call mom", I(30)),
            ("remind me in an hour to call mom", I(60)),
            ("remind me to call mom in an hour and a half", I(90)),
            ("remind me to call mom in one and a half hours", I(90)),
            ("remind me to call mom in 2 hours and 15 minutes", I(135)),
            ("remind me in 1.5 hours to eat", I(90)),
            ("remind me to eat in twenty five minutes", I(25)),
            ("remind me to eat at 5 pm", D(17)),
            ("remind me to eat at 17:30", D(17,30)),
            ("remind me at 6 pm to buy 2 breads", D(18)),
            ("remind me tomorrow at 9 am to call the bank", D(9,0,1)),
            ("remind me to call the bank tomorrow at 9", D(9,0,1)),
            ("remind me to call the bank at 9 tomorrow morning", D(9,0,1)),
            ("remind me tonight at 9 to take pills", D(21)),
            ("remind me at 8 in the evening to take pills", D(20)),
            ("remind me to take pills at 8 tonight", D(20)),
            ("set a timer for 10 minutes", I(10)),
            ("set a timer for an hour", I(60)),
            ("set a timer for one hour and 20 minutes", I(80)),
            ("timer 3 minutes", I(3)),
            ("set a 15 minute timer", I(15)),
            ("set a timer for 90 seconds", I(1.5)),
            ("set a timer for a minute and a half", I(1.5)),
            ("set a timer for two and a half minutes", I(2.5)),
            ("wake me up in 20 minutes", I(20)),
            ("wake me up in half an hour", I(30)),
            ("remind me to call Anna in 10 minutes please", I(10)),
            ("can you remind me to call Anna in 10 minutes", I(10)),
            ("remind me about the meeting at 3:15 pm", D(15,15)),
            ("remind me to pay rent at 10 am tomorrow", D(10,0,1)),
            ("remind me the day after tomorrow at 10 am to pay rent", D(10,0,2)),
            ("set an alarm for 7 o'clock", D(7)),
            ("set an alarm for 7 in the morning", D(7)),
            ("alarm at 5:05 am", D(5,5)),
            ("set an alarm for 12:30 am", D(0,30)),
            ("set an alarm for 12 pm", D(12)),
            ("wake me at twenty past seven", D(7,20)),
            ("wake me up at seven thirty", D(7,30)),
            ("wake me up at ten to eight", D(7,50)),
            ("remind me at ten to eight pm to call mom", D(19,50)),
            ("set an alarm for 5 past 6 am", D(6,5)),
            ("set an alarm for five to one pm", D(12,55)),
            ("remind me at five to eat", N(5)),
            ("remind me at 6 pm to buy two breads", D(18)),
            ("set a timer for forty five minutes", I(45)),
            ("set a timer for thirteen minutes", I(13)),
            ("set a timer for one hour and a half", I(90)),
            ("remind me in 2 hours and a half to eat", I(150)),
            ("set an alarm for the day after tomorrow at 7 am", D(7,0,2)),
            ("wake me up the day after tomorrow morning at 7", D(7,0,2)),
            ("wake me up at eight fifteen", D(8,15)),
            ("set an alarm for six oh five am", D(6,5)),
            ("remind me at seven to call ten people", N(7)),
            ("set a twenty five minute timer", I(25)),
            ("remind me in fifty minutes to eat", I(50)),
            ("remind me at 7 thirty pm to eat", D(19,30))]


def understood(sentence):
    reply = tools.quick_reply(sentence)
    assert reply is not None, f"left to the AI: {sentence}"
    reminders = tools.Reminders()
    reminders.items = []
    said = tools.run_actions(reply[1], reminders)[0]
    assert len(reminders.items) == 1, (sentence, reply, said)
    return reminders.items[0], said


wrong = []
for now in (dt.datetime(2026, 12, 22, 13, 50, 7), dt.datetime(2026, 12, 22, 23, 58, 30), dt.datetime(2026, 12, 23, 0, 3), dt.datetime(2026, 12, 23, 6, 59, 59),
            dt.datetime(2026, 12, 31, 23, 30), dt.datetime(2027, 1, 1, 12, 0), dt.datetime(2028, 2, 28, 21, 0, 1)):
    for sentence, wanted in times():
        item, said = understood(sentence)
        got = dt.datetime.fromtimestamp(item["due"])
        if abs((got - wanted).total_seconds()) > 1:
            wrong.append((f"at {now:%d %H:%M}", sentence, f"{wanted:%d %H:%M:%S}", f"{got:%d %H:%M:%S}"))
assert not wrong, "\n".join(map(str, wrong))
now = dt.datetime(2026, 12, 22, 13, 50)

# the words to remember stay whole, without pieces of the time
for sentence, words in (("remind me to call mom in an hour and a half", "call mom"), ("remind me at seven to call ten people", "call ten people"),
                        ("remind me at 6 pm to buy two breads", "buy two breads"), ("remind me at ten to eight pm to call mom", "call mom"),
                        ("remind me the day after tomorrow at 10 am to pay rent", "pay rent"), ("remind me to pay rent the day after tomorrow at 10 am", "pay rent"),
                        ("remind me to eat in twenty five minutes", "eat"), ("remind me to eat at twenty past seven", "eat")):
    assert understood(sentence)[0]["text"].lower() == words, (sentence, understood(sentence)[0]["text"])
said = understood("remind me the day after tomorrow at 10 am to pay rent")[1]
assert f"on {now + dt.timedelta(days=2):%A}" in said[0], said        # never "tomorrow"
print(f"times: ok ({len(times())} sentences)")
