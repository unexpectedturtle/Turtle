"""What Turtle makes of a sentence with a reminder, a day, several wishes or a correction in it. Nothing may be dropped silently."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import datetime as dt
import inspect
import re
import time
import types

import agenda
import memory
import tools

NOW = dt.datetime(2026, 12, 22, 15, 30)          # a Tuesday


class Clock(dt.datetime):
    @classmethod
    def now(cls, tz=None): return cls(*NOW.timetuple()[:6])


class Today(dt.date):
    @classmethod
    def today(cls): return cls(NOW.year, NOW.month, NOW.day)


tools.dt = agenda.dt = types.SimpleNamespace(datetime=Clock, date=Today, timedelta=dt.timedelta, time=dt.time)
tools.time = types.SimpleNamespace(**{name: getattr(time, name) for name in dir(time) if not name.startswith("_")})
tools.time.time = lambda: NOW.timestamp()
tools._installed = lambda name: name in ("spotify", "chrome", "notion")


def kept(sentence, *before):
    """The reminders after saying this, soonest first, and what Turtle said."""
    reminders = tools.Reminders()
    reminders.items = [{"text": text, "due": due.timestamp(), **more} for text, due, more in before]
    reply = tools.quick_reply(sentence)
    assert reply, f"left to the AI: {sentence}"
    said = tools.run_actions(reply[1], reminders)[0]
    return reminders, " ".join(said)


def shown(reminders):
    return [f"{dt.datetime.fromtimestamp(i['due']):%a %d %H:%M}" + (f" {i['repeat']}" if i.get("repeat") else "") for i in reminders.items]


# ---- the words come back whole, and never with the opposite meaning
ALARM = "Wake up! It's your alarm"
for sentence, words in {
        "remind me about the meeting at 3:15 pm": "the meeting", "remind me about the meeting with Anna in 20 minutes": "the meeting with Anna",
        "remind me at 6 pm about the football match": "the football match", "remind me of mom's birthday tomorrow at 9 am": "mom's birthday",
        "remind me that the pizza is ready in 10 minutes": "the pizza is ready", "remind me in 10 minutes that the pizza is ready": "the pizza is ready",
        "remind me at 6 pm that I said yes to Anna": "I said yes to Anna", "remind me not to forget the keys at 5 pm": "don't forget the keys",
        "remind me at 5 pm not to eat sugar": "don't eat sugar", "remind me at 6 pm to go to the gym": "go to the gym",
        "remind me to talk to Sam in 5 minutes": "talk to Sam", "remind me to call the doctor at 10 am tomorrow": "call the doctor",
        "remind me to watch the game at 9 tonight": "watch the game", "remind me to buy milk and eggs at 5 pm": "buy milk and eggs",
        "remind me at 7 pm to listen to music for 20 minutes": "listen to music for 20 minutes", "remind me to study for 2 hours at 4 pm": "study for 2 hours",
        "remind me at 5 pm to pay 50 euros": "pay 50 euros", "remind me at 5 pm to be at the station at 6": "be at the station at 6",
        "remind me to be at school at 8 at 7 am": "be at school at 8", "remind me every day at 9 am to take my pills": "take my pills",
        "remind me to email the teacher about the exam at 4 pm": "email the teacher about the exam", "remind me in an hour": "Your reminder",
        "remind me in 2 hours that my show starts": "my show starts", "remind me about dinner at 7": "dinner", "/remind call mom in 15 minutes": "call mom",
        "wake me up at 7 to go running": "Wake up! Go running", "wake me up at 6 for school": "Wake up! It's your school alarm", "set a reminder at 5 pm for the dentist": "the dentist",
        "set a reminder for friday at 5 to call mom": "call mom", "remind me at 5 to buy milk and set the table": "buy milk and set the table",
        "remind me to eat at 5 and play music": "eat and play music", "set a timer for 10 minutes for the pasta": "Your timer for the pasta is done",
        "set a pasta timer for 10 minutes": "Your pasta timer is done", "set a timer for 10 minutes to check the oven": "Your timer is done: check the oven",
        "set a timer for 10 minutes": "Your timer is done", "set a new timer for 10 minutes": "Your timer is done"}.items():
    got = [i["text"] for i in kept(sentence)[0].items]
    assert got == [words], (sentence, got)

# ---- days and dates
DAYS = """set an alarm for 7 on weekdays | Wed 23 07:00 weekdays
wake me up at 7 monday to friday | Wed 23 07:00 weekdays
wake me up on weekday mornings at 7 | Wed 23 07:00 weekdays
set an alarm for 9 on weekends | Sat 26 09:00 weekends
remind me every monday at 5 to call mom | Mon 28 17:00 weekly
remind me on mondays at 5 to call mom | Mon 28 17:00 weekly
remind me every tuesday at 5 pm to call mom | Tue 22 17:00 weekly
remind me every tuesday at 2 pm to call mom | Tue 29 14:00 weekly
remind me every friday evening at 7 to rest | Fri 25 19:00 weekly
remind me every evening at 9 to take pills | Tue 22 21:00 daily
remind me on december 25 at 5 to call mom | Fri 25 17:00
remind me to call mom on the 25th at 5 pm | Fri 25 17:00
remind me on january 8 at 10 to pay rent | Fri 08 10:00
remind me in 2 days at 5 to call mom | Thu 24 17:00
remind me in a week at 10 am to call mom | Tue 29 10:00
remind me on friday at 5 to call mom | Fri 25 17:00
remind me at 6 pm to prepare for monday | Tue 22 18:00
remind me at 8 pm to get ready for tomorrow | Tue 22 20:00
remind me tomorrow at 6 pm about friday's exam | Wed 23 18:00
in 10 minutes remind me to eat | Tue 22 15:40
tomorrow at 9 remind me to call mom | Wed 23 09:00
i have an exam tomorrow so set an alarm for 7 | Wed 23 07:00
remind me 10 minutes from now to eat | Tue 22 15:40
remind me in a couple of hours to eat | Tue 22 17:30
remind me in 5 to eat | Tue 22 15:35
remind me at 5 to eat | Tue 22 17:00
remind me at 3 to call mom | Wed 23 15:00
remind me at 3 in the afternoon to call mom | Wed 23 15:00
remind me at 3 at night to call mom | Wed 23 03:00
remind me tonight at 1 to check the oven | Wed 23 01:00
remind me tomorrow night at 1 to check the oven | Thu 24 01:00
remind me at 12 at night to sleep | Wed 23 00:00
remind me at 5 to say good night to mom | Tue 22 17:00
remind me at 17 to eat | Tue 22 17:00
wake me up at 3 at night | Wed 23 03:00
wake me up at 5 | Wed 23 05:00
set a timer for five | Tue 22 15:35
set an alarm for 7 and for 8 | Wed 23 07:00, Wed 23 08:00
set alarms for 7, 7:10 and 7:20 | Wed 23 07:00, Wed 23 07:10, Wed 23 07:20
set a timer for 5 minutes and another for 10 minutes | Tue 22 15:35, Tue 22 15:40
set a timer for 5 minutes and 10 minutes | Tue 22 15:35, Tue 22 15:40
set a timer for 1 hour and 20 minutes | Tue 22 16:50
set an alarm for 7 and a timer for 5 minutes | Tue 22 15:35, Wed 23 07:00
remind me to eat at 5 and take my pills at 6 | Tue 22 17:00, Tue 22 18:00
remind me tomorrow at 5 to eat and at 6 to sleep | Wed 23 17:00, Wed 23 18:00
remind me to drink water at 5 and 6 | Tue 22 17:00, Tue 22 18:00
Set an alarm for 7. No, for 8. | Wed 23 08:00
Set an alarm for 7, no, 8. | Wed 23 08:00
Set an alarm for 7. Sorry, set an alarm for 8. | Wed 23 08:00
Set a timer for 5 minutes. No, 10 minutes. | Tue 22 15:40
Set a timer for five minutes. Make it ten. | Tue 22 15:40
Remind me at 5 to call mom. No, wait, at 6. | Tue 22 18:00"""
for line in DAYS.splitlines():
    sentence, wanted = line.split(" | ")
    got = ", ".join(shown(kept(sentence)[0]))
    assert got == wanted, (sentence, wanted, got)
assert [i["text"] for i in kept("remind me to eat at 5 and take my pills at 6")[0].items] == ["eat", "take my pills"]
assert [i["text"] for i in kept("remind me to drink water at 5 and 6")[0].items] == ["drink water", "drink water"]
for sentence, said in (("set an alarm for 7", "Okay, I'll wake you tomorrow at 7:00 AM."), ("remind me at 5 to eat", "Okay, I'll remind you at 5:00 PM."),
                       ("remind me on january 8 at 10 to pay rent", "Okay, I'll remind you on Friday, January 8 at 10:00 AM."),
                       ("remind me every monday at 5 to call mom", "Okay, I'll remind you every Monday at 5:00 PM."),
                       ("set an alarm for 7 on weekdays", "Okay, I'll wake you every weekday at 7:00 AM.")):
    assert kept(sentence)[1] == said, (sentence, kept(sentence)[1])

# a reminder that comes back does so on the right day; an AI's date counts too
friday = dt.datetime(2026, 12, 18, 7, 0)
for repeat, wanted in (("weekdays", "Wed 23 07:00"), ("weekends", "Sat 26 07:00"), ("weekly", "Fri 25 07:00"), ("daily", "Wed 23 07:00")):
    reminders = tools.Reminders()
    reminders.items = [{"text": ALARM, "due": friday.timestamp(), "repeat": repeat}]
    assert len(reminders.pop_due()) == 1 and shown(reminders) == [f"{wanted} {repeat}"], (repeat, shown(reminders))
    assert tools.REPEATS[repeat][1] in reminders.describe()
for day, wanted in (("2026-12-25", "Fri 25 17:00"), ("december 25", "Fri 25 17:00"), ("friday morning", "Fri 25 17:00"), ("today", "Tue 22 17:00")):
    reminders = tools.Reminders()
    reminders.items = []
    reminders.add("eat", at="17:00", day=day)
    assert shown(reminders) == [wanted], (day, shown(reminders))
for words, date in (("dentist on 7 may at 3 pm", "2027-05-07"), ("dentist at 7 maybe", None), ("party at 5 may 12", "2027-05-12"), ("exam 25 december", "2026-12-25"), ("exam on the 5th of march", "2027-03-05")):
    day = agenda.when_in(words)[0]
    assert (day and day.isoformat()) == date, (words, day)
reminders = tools.Reminders()
reminders.items = []
assert reminders.add("eat", at="17:00", day="someday").startswith("Sorry") and not reminders.items
for odd in (["daily"], {"a": 1}, 7, "sometimes"):              # an AI's odd value: once, and never a crash
    assert tools.run_actions([{"type": "set_reminder", "text": "eat", "at": "17:00", "repeat": odd}], reminders)[0] == ["Okay, I'll remind you at 5:00 PM."], odd
    assert not tools._is_reminder({"text": "eat", "due": 1, "repeat": odd}) or isinstance(odd, str)

# ---- moving one: the old time is gone
seven = (ALARM, dt.datetime(2026, 12, 23, 7, 0), {})
for sentence, wanted in (("move my alarm to 8", "Wed 23 08:00"), ("change the alarm from 7 to 8:30", "Wed 23 08:30"), ("make my alarm 8 instead of 7", "Wed 23 08:00"),
                         ("push my alarm by 10 minutes", "Wed 23 07:10"), ("move my alarm to friday at 9", "Fri 25 09:00"), ("move my alarm to 6 pm", "Wed 23 18:00"),
                         ("move my alarm to friday", "Fri 25 07:00"), ("move my alarm from 7 to 8 on friday", "Fri 25 08:00")):
    assert shown(kept(sentence, seven)[0]) == [wanted], (sentence, shown(kept(sentence, seven)[0]))
evening = ("call mom", dt.datetime(2026, 12, 22, 17, 0), {})
assert shown(kept("move my call mom reminder to 6", evening)[0]) == ["Tue 22 18:00"]
assert shown(kept("add 5 minutes to my timer", ("Your timer is done", NOW + dt.timedelta(minutes=3), {}))[0]) == ["Tue 22 15:38"]
assert "couldn't find" in kept("move my alarm to 8")[1]
assert "Which one" in kept("move my alarm to 9", seven, (ALARM, dt.datetime(2026, 12, 23, 8, 0), {}))[1].replace("Tell me which one", "Which one")
assert kept("cancel all my alarms and reminders", seven, evening)[0].items == []

# ---- questions and remarks set nothing
for sentence in ("Do I have an alarm for 7?", "Is there an alarm at 7?", "What alarm is set for 7?", "When is my alarm for tomorrow at 7?", "How many alarms are set for 7?"):
    assert tools.quick_reply(sentence)[1] == [{"type": "reminders", "do": "list"}], sentence
for sentence in ("Did you set the alarm for 7?", "How do I set an alarm for 7?", "What happens if I set an alarm for 7?", "The alarm at 7 was too loud", "I set an alarm for 7",
                 "I have an alarm at 7", "My alarm rang at 7", "The timer for 5 minutes is over", "Your reminder at 5 was late", "What did you remind me at 5?", "Wake me up before 7",
                 "Wake me up at 7 or 7:30", "Set an alarm for 7 maybe 7:30", "Set a timer for 5 minutes. No, don't.", "Set a timer for 5 minutes. No.", "Remind me at 5 to eat. Never mind."):
    assert tools.quick_reply(sentence) is None, (sentence, tools.quick_reply(sentence))
assert "every day" in kept("remind me every hour to drink water")[1] and not kept("remind me every hour to drink water")[0].items      # it says what it can't


# ---- several wishes: all of them, or the brain gets the whole sentence
def short(sentence):
    reply = tools.quick_reply(sentence)
    if reply is None:
        return "AI"
    return ", ".join(str(a.get("do") or a.get("key") or a.get("name") or a.get("url") or a.get("query") or a.get("minutes") or a.get("at") or a["type"]) for a in reply[1]) or reply[0]


WISHES = """Add milk to my to-do list. Set a timer for 3 minutes. What time is it? | add, 3.0, answer
Set a timer for 5 minutes and tell me a joke | 5.0, fun
Set a timer for 5 minutes, mute the laptop and open Spotify | 5.0, mute, spotify
Open Spotify, then set a timer for 5 minutes | spotify, 5.0
Play Shake It Off and turn the volume up | shake it off, volume_up
Lock the laptop and remind me at 5 to eat | lock, 5 pm
Cancel my alarm and set an alarm for 8 | cancel, 8
Go to sleep and wake me up at 7 | 7, sleep
Wait. Open Spotify. | spotify
Open Spotify. No, open Chrome. | chrome
I'm tired. No, wait, open Spotify. | AI
Set the volume to 20. No, 30. | volume
Open YouTube and play Shake It Off | shake it off
Open YouTube and search for cats | cats
Set a timer for 5 minutes. How do I boil eggs? | AI
Open Spotify. What's the capital of France? | AI
Set a timer for 5 minutes and call it pasta | AI
Turn off the lights and lock the door | AI
Open Spotify. I mean Notion or Chrome. | AI
Set the volume to 20. No mute. | AI
Play Give and Take | give and take
Play Show and Tell | show and tell
Play rock and roll | rock and roll
Take a note buy milk and call mom | add
Add call mom and send the letter to my to-do list | add
Text Anna I'm late and play music | contact_send
Text Anna I'm late. Call me when you can. | contact_send
send Anna a message saying I'm late, sorry! | contact_send
Type open the door and close the window | dictate
Don't open Spotify and close Chrome | AI
Set a timer for 5 minutes and louder | 5.0, volume_up
Set a timer for 5 minutes and screenshot | 5.0, screenshot
Turn off the music and the keyboard light | play_pause_off, keyboard
Open Spotify and screenshot | spotify, screenshot
Send me a screenshot and set a timer for 5 minutes | screenshot, 5.0
Send my reminders to Telegram and set a timer for 5 minutes | copy_on, 5.0
Set a timer for 5 minutes and text Anna I'm late | 5.0, contact_send
Send my brother a picture and set a timer for 5 minutes | AI
Write my brother a letter and play music | AI
Text Anna I'm late and set a timer for 5 minutes | I'm not sure where your words end, so I sent and did nothing. Please say each wish on its own.
Text Anna I'm late. Set a timer for 5 minutes. | I'm not sure where your words end, so I sent and did nothing. Please say each wish on its own.
Set a timer for 5 minutes and text Anna I'm late and open the door | I'm not sure where your words end, so I sent and did nothing. Please say each wish on its own.
Take a note buy milk and set a timer for 5 minutes | AI
Take a note buy milk and turn left | add
Play some music and louder | play_music, volume_up
Play Thunder and brighter | thunder, brightness_change
Open Spotify, and like this song. | like
Cancel all my alarms and reminders | cancel
Send me a screenshot and what time is it | screenshot, answer
Open Chrome and Spotify | chrome, spotify
Close Chrome and Spotify | chrome, spotify
Old, no date | AI"""
for line in WISHES.splitlines():
    sentence, wanted = line.split(" | ")
    assert short(sentence) == wanted, (sentence, wanted, short(sentence), tools.quick_reply(sentence))
assert tools.quick_reply("Open YouTube and play Shake It Off")[1][0]["app"] == "youtube"
assert tools.quick_reply("Text Anna I'm late. Call me when you can.")[1][0]["say"] == "I'm late. Call me when you can."
assert tools.quick_reply("Take a note buy milk and call mom")[1][0]["text"] == "buy milk and call mom"

assert tools.quick_reply("Turn off the music and keyboard light")[1][1]["value"] == 0
assert tools.quick_reply("Turn off the keyboard light and the music")[1] == [*tools.quick_reply("turn off the keyboard light")[1], *tools.quick_reply("turn off the music")[1]]
assert tools.quick_reply("Set a timer for rice and peas for 10 minutes")[1][0]["text"] == "Your timer for rice and peas is done"

# whichever two wishes you join: both are done, or the AI gets the sentence. None is lost, none gets the other's number.
ONES = """set a timer for 5 minutes|wake me up at 7|turn the volume up|louder|brighter|brightness 40|screenshot|mute the laptop|play music|pause the music|
keyboard light off|open spotify|dashboard|what time is it|tell me a joke|good morning|show my to-do list|cancel my alarms|lock the laptop|am I free tomorrow|
start a focus timer|send me a screenshot|say that again|go to sleep""".replace("\n", "").split("|")
alone = {}
for one in ONES:
    say, actions = tools.quick_reply(one) or ("", [])
    alone[one] = actions or [{"type": "answer", "text": say}]
    assert actions or say, one
doable = set(re.findall(r'kind == "(\w+)"', inspect.getsource(tools.run_actions)))
both, lost = 0, []
for one in ONES:
    for other in ONES:
        reply = tools.quick_reply(f"{one[0].upper()}{one[1:]} and {other}")
        both += reply is not None
        if (one, other) == ("open spotify", "play music") or one in other or other in one:       # one wish: playing opens Spotify
            continue
        if reply and not (all(a in reply[1] for a in alone[one] + alone[other]) and all(a["type"] in doable for a in reply[1])):
            lost.append((one, other, reply))
assert not lost, "\n".join(map(str, lost))
assert both > len(ONES) ** 2 / 2, both                         # and most of them without the AI

# cancelling alarms and timers leaves the other reminders alone
ALL = [("call mom", NOW + dt.timedelta(hours=1), {}), (ALARM, NOW + dt.timedelta(hours=9), {}), ("Your timer is done", NOW + dt.timedelta(minutes=9), {})]
for sentence, left in (("cancel my alarms and my timers", ["call mom"]), ("Delete all timers and alarms", ["call mom"]), ("cancel my alarm and my timer", ["call mom"]),
                       ("cancel my timers", ["call mom", ALARM]), ("cancel all my alarms and reminders", ["Your timer is done"]), ("cancel all my reminders", [ALARM, "Your timer is done"])):
    assert [i["text"] for i in kept(sentence, *ALL)[0].items] == left, (sentence, kept(sentence, *ALL)[0].items)

# a fact is remembered once, also next to another wish
facts = []
memory.add_fact = lambda fact: facts.append(fact)
assert short("Remember that I like tea. Set a timer for 5 minutes.") == "answer, 5.0" and facts == ["You like tea"], facts
facts.clear()
tools.quick_reply("Remember that I like tea. It is good.")
assert len(facts) == 1, facts
facts.clear()
assert short("Set a timer for 5 minutes and remember that I like tea") == "5.0, answer" and facts == ["You like tea"], facts
facts.clear()                                                  # the brain gets these: nothing is stored while reading
for sentence in ("Remember that I like tea. No, coffee.", "Remember that I like tea. Never mind.", "Can you remember that I like tea and set a timer for 5 minutes"):
    assert tools.quick_reply(sentence) is None and not facts, (sentence, facts)

# "remind me again" and "snooze" repeat what just rang
import missed
missed.load = lambda: [{"text": "call mom", "at": NOW.timestamp() - 60}]
assert kept("remind me again in 10 minutes")[0].items[0]["text"] == "call mom" == kept("snooze")[0].items[0]["text"]
missed.load = lambda: []
assert kept("snooze")[0].items[0]["text"] == ALARM

# long texts stay quick
for text in ("remind me at 5 and " * 60, "set an alarm for 7 and 8, " * 60, "open spotify and " * 80, "word at 5 in 6 minutes, no, " * 60, "a, b and c. " * 100):
    start = time.perf_counter()
    tools.quick_reply(text)
    assert time.perf_counter() - start < 1.5, (text[:30], time.perf_counter() - start)
print(f"wishes: ok ({len(DAYS.splitlines()) + len(WISHES.splitlines())} sentences)")
