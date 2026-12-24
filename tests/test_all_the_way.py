""""All the way up", "stop playing", "delete the reminder about Mom", "cancel tomorrow's meeting": ordinary words, done at once."""
import isolate  # noqa: F401  (first: throwaway data folder)
import datetime as dt
import json
import re

import agenda
import config
import tools


def does(words):
    quick = tools.quick_reply(words)
    return quick and quick[1] and quick[1][0]


for words in ("Turn the brightness all the way up", "Make the screen as bright as possible", "Highest brightness", "Brightness all the way up please", "Turn the screen all the way up"):
    assert does(words) == {"type": "laptop", "do": "brightness", "value": 100}, (words, does(words))
for words in ("Brightness all the way down", "Lowest brightness", "Make the screen as dark as possible"):
    assert does(words) == {"type": "laptop", "do": "brightness", "value": 5}, (words, does(words))
for words in ("Turn the volume all the way up", "Turn the sound all the way up", "Highest volume", "Turn the volume up to the max", "Turn it all the way up", "Make it as loud as possible", "Turn the music all the way up"):
    assert does(words) == {"type": "laptop", "do": "volume", "value": 100}, (words, does(words))
for words in ("Volume all the way down", "Turn the sound all the way down", "Lowest volume"):
    assert does(words) == {"type": "laptop", "do": "volume", "value": 0}, (words, does(words))
for words, change in (("Turn the brightness up", 20), ("Dim the screen", -20)):                        # as before
    assert does(words) == {"type": "laptop", "do": "brightness_change", "value": change}, words
assert does("Turn off the keyboard light")["do"] == "keyboard" and does("Turn the keyboard light all the way up")["do"] == "keyboard"
for words in ("Why is the brightness all the way up", "The road goes all the way up the hill", "What is the highest volume of a cube"):
    assert (does(words) or {}).get("type") != "laptop", (words, does(words))

for words, key in (("Stop playing", "play_pause_off"), ("Stop playing music", "play_pause_off"), ("Go back one song", "previous"), ("Go back a song", "previous"), ("Go to the next song", "next"), ("Skip to the next song", "next"),
                   ("Next song", "next"), ("Play the previous song", "previous")):
    assert does(words) == {"type": "media", "key": key}, (words, does(words))
assert does("Keep playing") == {"type": "play_music", "query": ""}
for words in ("Stop playing games with me", "Go back"):
    assert (does(words) or {}).get("type") != "media", (words, does(words))

for words, do, text in (("Check off call Bob on my to-do list", "done", "call bob"), ("Mark call Bob as done on my to-do list", "done", "call bob"), ("Tick call Bob off my list", "done", "call bob"),
                        ("Check off call Bob", "done", "call bob"), ("Add milk to my list of tasks", "add", "milk"), ("Please add milk to my list of things to do", "add", "milk")):
    assert does(words) == {"type": "todo", "do": do, "text": text}, (words, does(words))
assert does("Check my to-do list") == {"type": "todo", "do": "read"}

for words in ("Please play the next song", "Can you play the next song", "Could you please skip this song please", "Can you skip", "Please go to the next song", "Could you please play the next song now"):
    assert does(words) == {"type": "media", "key": "next"}, (words, does(words))
assert does("Please play the previous song") == {"type": "media", "key": "previous"}
assert does("Play Please Please Me")["query"].lower() == "please please me" and does("Can you play Last Christmas")["query"].lower() == "last christmas"
assert does("Set the volume to 90% now") == does("Set the volume to 90%")
# "just" and "now" change nothing in a short command
for words, plain in (("Pause now", "Pause"), ("Just lock my laptop", "Lock my laptop"), ("Hey, now open Discord for me", "Open Discord"), ("Play the next song right now", "Play the next song"),
                     ("Just take a screenshot right now, please", "Take a screenshot"), ("Now open Chrome, please", "Open Chrome"), ("Turn the volume to 50 now", "Turn the volume to 50"),
                     ("Turtle, turn on turbo mode now", "Turn on turbo mode"), ("How's my battery right now?", "How's my battery")):
    assert does(plain) and does(words) == does(plain), (words, does(words), does(plain))
assert does("Remind me tomorrow at 5 to say it right now")["text"] == "say it right now"
assert does("Make a note: I can do it now")["text"] == "I can do it now"
assert (does("Play the Right Now album") or {}).get("query", "").lower().startswith("the right now") or does("Play the Right Now album") is None or "right now" in str(does("Play the Right Now album")).lower()

# reminders, by what they are about and by day
today = dt.date.today()
for words, left in (("Delete the reminder about Mom", ["buy milk", "pay rent"]), ("Cancel the reminder for tomorrow", ["call Mom", "pay rent"]), ("Cancel my reminder to pay rent", ["call Mom", "buy milk"]),
                    (f"Cancel my {today + dt.timedelta(days=3):%A} reminder", ["call Mom", "buy milk"]), ("Delete the reminder about Dad", ["call Mom", "buy milk", "pay rent"])):
    r = tools.Reminders(config.DATA_DIR / "all_the_way.json")
    r.items = []
    for text, days in (("call Mom", 2), ("buy milk", 1), ("pay rent", 3)):
        r.add(text, at="5 pm", day=(today + dt.timedelta(days=days)).isoformat())
    assert len(r.items) == 3, r.items
    action = does(words)
    r.cancel(action["kind"], action["what"])
    assert sorted(x["text"] for x in r.items) == sorted(left), (words, action, r.items)

# never the wrong one, and never more than you meant
def after(saved, words):
    r = tools.Reminders(config.DATA_DIR / "all_the_way.json")
    r.items = []
    for text, more in saved:
        r.add(text, **more)
    assert len(r.items) == len(saved), r.items
    action = does(words)
    said = " ".join(tools.run_actions([action], r)[0]) if action and action.get("do") == "cancel" else ""
    return said, sorted(x["text"] for x in r.items)


tomorrow, later = {"at": "7 am", "day": "tomorrow"}, {"at": "5 pm", "day": (today + dt.timedelta(days=3)).isoformat()}
for words in ("Cancel my alarm for tomorrow", f"Cancel my alarm for {today + dt.timedelta(days=1):%A}"):
    said, left = after([("Wake up! It's your alarm", {"at": "7 am", "repeat": "daily"})], words)       # one day is not all days
    assert len(left) == 1 and "repeats" in said and "7 AM" in said, (words, said, left)
assert after([("Wake up! It's your alarm", {"at": "7 am", "repeat": "daily"})], "Cancel my 7 am alarm")[1] == []
assert after([("Wake up! It's your alarm", tomorrow)], "Cancel my alarm for tomorrow")[1] == []
assert after([("buy tomatoes", later)], "Delete the reminder about Tom")[1] == ["buy tomatoes"]
assert after([("take pills", later), ("call Mom", later)], "Cancel my pill reminder")[1] == ["call Mom"]
name = f"{today + dt.timedelta(days=3):%A}"
said, left = after([(f"submit the {name} report", tomorrow), ("call Mom", later)], f"Cancel the reminder for {name}")
assert len(left) == 2 and "which one" in said, (said, left)
for words in ("Cancel my reminders about", "Delete my reminders on", "Cancel my alarms for"):
    said, left = after([("call Mom", later), ("Wake up! It's your alarm", tomorrow)], words)
    assert len(left) == 2, (words, said, left)
assert after([("call Mom", later), ("buy milk", tomorrow)], "Cancel my reminders")[1] == []

# the other words and the time come first, then the day
day_after = f"{today + dt.timedelta(days=4):%A}"
next_day = {"at": "5 pm", "day": (today + dt.timedelta(days=4)).isoformat()}
daily = ("Wake up! It's your alarm", {"at": "7 am", "repeat": "daily"})
trash = ("take out the trash", {"at": "6 pm", "day": name, "repeat": "weekly"})
said, left = after([daily, trash], f"Cancel my {name} reminder")
assert left == [daily[0]] and "trash" in said, (said, left)
said, left = after([(f"submit the {name} report", tomorrow), ("take pills", {"at": "8 pm", "repeat": "daily"})], f"Cancel the reminder for {name}")
assert len(left) == 2 and "which one" in said, (said, left)
said, left = after([(f"submit the {name} report", tomorrow), ("call Mom", later)], f"Cancel the reminder to submit the {name} report")
assert left == ["call Mom"], (said, left)
alarm = "Wake up! It's your alarm"
assert after([(alarm, later), (alarm, next_day)], f"Cancel my alarms for {name} and {day_after}")[1] == []
assert after([(alarm, later), (alarm, next_day), (alarm, tomorrow)], f"Cancel my alarm for {name} and {day_after}")[1] == [alarm]
said, left = after([(alarm, later)], f"Cancel my alarms for {name} and {day_after}")
assert left == [] and day_after in said, (said, left)
# "every Monday" is the one that comes back, not everything on that day
said, left = after([trash, ("dentist", {"at": "10 am", "day": (today + dt.timedelta(days=3)).isoformat()})], f"Cancel my reminder for every {name}")
assert left == ["dentist"], (said, left)
said, left = after([daily, (alarm, {"at": "9 am", "day": "tomorrow"})], "Cancel my alarm for tomorrow")
assert left == [alarm] and "7 AM" in said, (said, left)                                # the other one still rings: say so
assert after([daily, ("dentist", later)], "Cancel my daily alarm")[1] == ["dentist"]
two = [(alarm, {"at": "7 am", "day": "tomorrow"}), (alarm, {"at": "9:30 am", "day": "tomorrow"})]
said, left = after(two, "Cancel my alarm")
assert len(left) == 2 and "7 AM" in said and "9:30 AM" in said, said                   # two alarms have the same name: their times say which
said, left = after(two, "Cancel my next alarm")
assert len(left) == 1 and "7:00 AM" in said, (said, left)
assert after([("call Mom", tomorrow), ("buy milk", later)], "Cancel tomorrow's reminder")[1] == ["buy milk"]
assert after([("call Mom", tomorrow), ("buy milk", later)], "Cancel the reminder that says call Mom")[1] == ["buy milk"]
assert after([("call Mom", tomorrow), ("plan next week", later)], "Cancel my reminder to plan next week")[1] == ["call Mom"]
# "at 5" is a time, "5" can be a word
apples = [("buy 5 apples", {"at": "3 pm", "day": "tomorrow"}), ("call Mom", {"at": "5 pm", "day": "tomorrow"})]
assert after(apples, "Cancel my reminder at 5")[1] == ["buy 5 apples"] and after(apples, "Cancel the reminder to buy 5 apples")[1] == ["call Mom"]
assert after([("be at 5 Main Street", later), ("call Mom", tomorrow)], "Cancel the reminder to be at 5 Main Street")[1] == ["call Mom"]
# only the daily ones; a reminder is not an alarm; next Friday is not today; one alarm for each day
once = (alarm, {"at": "9 am", "day": "tomorrow"})
assert after([daily, once, ("call Mom", later)], "Turn off my daily alarms")[1] == ["call Mom", alarm] or after([daily, once, ("call Mom", later)], "Turn off my daily alarms")[1] == [alarm, "call Mom"]
for words in ("Cancel my reminders", "Cancel all my reminders", "Cancel all my reminders now", "Delete my reminders", "Clear all reminders"):      # alarms and timers stay
    assert len(after([daily, once, ("your 10 minute timer is done", later), ("call Mom", tomorrow), ("buy milk", later)], words)[1]) == 3, words
    said, left = after([daily, once], words)
    assert len(left) == 2 and "left them alone" in said, (said, left)
assert after([daily, once, ("call Mom", tomorrow)], "Cancel all my alarms and reminders")[1] == []
# a reminder can have "alarm", "focus" or "wake up" in it, and is still a reminder
mine = [("test the smoke alarm", later), ("focus on homework", later), ("wake up Anna", tomorrow), ("buy a timer", tomorrow)]
assert after([*mine, (alarm, later), ("Your timer is done", later)], "Cancel all my reminders")[1] == [alarm, "Your timer is done"]
for words in ("Cancel all my alarms", "Cancel my timers", "Cancel all my alarms and timers"):
    assert len(after(mine, words)[1]) == 4, (words, after(mine, words))
for words in ("Cancel my next alarm", "Cancel my 7 am alarm", "Move my 7 am alarm to 9 am"):                  # there is no alarm: the reminder stays
    assert len(after([("test the smoke alarm", later), ("wake up Anna", {"at": "7 am", "day": "tomorrow"})], words)[1]) == 2, words
assert after([("the smoke alarm", later), (alarm, tomorrow)], "Cancel all my alarms")[1] == ["the smoke alarm"]
assert after([("the smoke alarm", later), (alarm, tomorrow)], "Cancel my reminders")[1] == [alarm]
for text in (alarm, "Wake up! It's your gym alarm", "Wake up! Call Mom", "wake up", "Wake up for work", "alarm", "Your morning alarm"):
    assert tools._is_alarm({"text": text}) and not tools._is_timer({"text": text}), text
for text in ("Your timer is done", "Your timer is done: check the oven", "Your timer for pasta is done", "Your pizza timer is done", "Pasta timer", "10 minute timer", "Focus time is over. Take a short break", "Pomodoro focus"):
    assert tools._is_timer({"text": text}) and not tools._is_alarm({"text": text}), text
for text in ("the smoke alarm", "test the smoke alarm", "wake up Anna", "buy a timer", "buy timer", "fix the timer", "focus on homework", "call Mom", "smoke alarm"):
    assert not tools._rings({"text": text}), text
assert after([*mine, (alarm, later)], "Cancel my smoke alarm reminder")[1].count("test the smoke alarm") == 0
assert after([("Your gym timer is done", later), ("gym", tomorrow)], "Cancel my next gym reminder")[1] == ["Your gym timer is done"]
seven_am = (alarm, {"at": "7 am", "day": "tomorrow"})
said, left = after([seven_am], "Cancel all my 7 am reminders")
assert left == [alarm], said
said, left = after([seven_am, ("call Mom", {"at": "9 pm", "day": "tomorrow"})], "Cancel my morning reminders")
assert len(left) == 2 and "no reminder like that" in said, said
said, left = after([seven_am], "Cancel all my reminders and alarms")
assert left == [] and "left them alone" not in said, said
assert after([(alarm, later), ("call Mom", {"at": "9 pm", "day": "tomorrow"})], "Cancel my next reminder")[1] == [alarm]
said, left = after([once, ("call Mom", later)], "Cancel my reminder for tomorrow")
assert len(left) == 2 and "alarm" in said, (said, left)
assert after([once, ("call Mom", later)], "Cancel my reminder")[1] == [alarm]
if dt.datetime.now().hour < 23:
    now_name = f"{today:%A}"
    assert after([("tonight", {"at": "11:58 pm", "day": "today"}), ("in a week", {"at": "5 pm", "day": (today + dt.timedelta(days=7)).isoformat()})], f"Cancel my reminder for next {now_name}")[1] == ["tonight"]
said, left = after([(alarm, later), (alarm, {"at": "8 am", "day": later["day"]})], f"Cancel my alarm for {name} and {day_after}")
assert len(left) == 2 and "There are 2" in said, (said, left)
start = __import__("time").time()
tools.quick_reply("Is my alarm" + " on monday" * 40 + " x")
assert __import__("time").time() - start < 1
assert does("Turn off for now") == {"type": "sleep"}
assert after([once, ("call Mom", {"at": "9 am", "day": "tomorrow"})], "Cancel my 9 am reminder")[1] == [alarm]
night = (alarm, {"at": "12 am", "day": later["day"]})
assert after([night], "Cancel my alarm at noon")[1] == [alarm] and after([night], "Cancel my alarm at midnight")[1] == []
for words in ("Put the timer on for 10 minutes", "Put the alarm on for 7"):
    assert (does(words) or {}).get("type") == "set_reminder", (words, does(words))
# "turn off my alarm at 9" is clear; and "all my reminders" leaves the alarms alone
assert after([once, ("call Mom", later)], "Turn off my alarm at 9 am")[1] == ["call Mom"] and after([once], "Turn off my alarm for tomorrow")[1] == []
assert "Which alarm" in does("Turn off the alarm that my brother set")["text"]
said, left = after([once, ("call Mom", later)], "Delete all my reminders")
assert left == [alarm] and said == "Cancelled: call Mom.", (said, left)
said, left = after([("gym", tomorrow), ("call Mom", later)], "Delete all my reminders")
assert left == [] and said == "Cancelled 2.", said

# words that are not all there, and words that only look the same
for words in ("Cancel my reminders about the", "Cancel my reminders about my", "Delete my reminders about that"):
    assert len(after([("call Mom", later), ("buy milk", tomorrow)], words)[1]) == 2, words
said, left = after([(alarm, later), (alarm, tomorrow), ("a", later), ("b", later), ("c", later)], "Cancel my alarm and my reminder")
assert len(left) == 5 and "which one" in said, (said, left)
assert len(after([("a", later), ("b", later)], "Cancel my reminder and")[1]) == 2
assert after([("revise the times tables", later)], "Delete the reminder about Tim")[1] == ["revise the times tables"]
for text, words in (("study C++", "Cancel my C++ reminder"), ("pay $50 back", "Delete the reminder to pay $50 back"), ("buy 5 apples", "Cancel the reminder to buy 5 apples"),
                    ("dentist's bill", "Cancel my dentist reminder"), ("check-up at the doctor", "Cancel my check-up reminder")):
    assert after([(text, later), ("call Mom", tomorrow)], words)[1] == ["call Mom"], words
said, left = after([("call Mom", later), ("buy milk", {"at": "8 am", "day": "tomorrow"})], "Cancel the reminder to call Mom at 8 am")
assert len(left) == 2, (said, left)                                                    # there is no such one: milk is not Mom
assert after([(alarm, {"at": "7 pm", "day": "tomorrow"}), ("call Mom", later)], "Cancel my 7 o'clock alarm")[1] == ["call Mom"]
assert after([(alarm, {"at": "7 pm", "day": "tomorrow"}), (alarm, {"at": "7 am", "day": "tomorrow"})], "Cancel my 7 am alarm")[1] == [alarm]
assert after([(alarm, later), ("call Mom", later)], "Cancel all my alarms and reminders")[1] == []

# moving: one alarm stays one alarm, however the new time is said
for words, clock in (("Move my alarm to 7 o'clock in the morning", (7, 0)), ("Change my alarm to half past 8 in the morning", (8, 30)), ("Move my alarm to 8 in the evening", (20, 0)),
                     ("Change my alarm to quarter to 6 am", (5, 45)), ("Can you move my alarm to seven thirty in the morning please", (7, 30)), ("Move my alarm to 12 at night", (0, 0))):
    r = tools.Reminders(config.DATA_DIR / "all_the_way.json")
    r.items = []
    r.add(alarm, at="9 am", day=later["day"])
    said = tools.run_actions([does(words)], r)[0]
    rings = [dt.datetime.fromtimestamp(x["due"]) for x in r.items]
    assert [(x.hour, x.minute) for x in rings] == [clock], (words, does(words), rings, said)
for words in ("Change my alarm to every weekday at 7", "Move my alarm to when the sun comes up at 6 am"):
    assert (does(words) or {}).get("type") != "set_reminder", (words, does(words))      # never a second one: the AI may think about it
assert does("Add a flight to my calendar tomorrow at 12 in the morning")["at"] == does("Add a flight to my calendar tomorrow at 12 o'clock in the morning")["at"] == "00:00" and does("Add lunch to my calendar tomorrow at 12")["at"] == "12:00"
def moved(saved, words):
    r = tools.Reminders(config.DATA_DIR / "all_the_way.json")
    r.items = []
    for text, more in saved:
        r.add(text, **more)
    action = does(words)
    said = " ".join(tools.run_actions([action], r)[0]) if action else ""
    return said, [(f"{dt.datetime.fromtimestamp(x['due']):%A %H:%M}", x.get("repeat", "")) for x in r.items]


seven, tomorrow_name = [(alarm, {"at": "7 am", "day": "tomorrow"})], f"{today + dt.timedelta(days=1):%A}"
for words, clock in (("Push my alarm to 8 o'clock", "08:00"), ("Bring my alarm forward to 6:30", "06:30"), ("Make my alarm 8 o'clock", "08:00"), ("Move tomorrow's alarm to 8 o'clock", "08:00"),
                     ("Move my alarm to noon", "12:00"), ("Move alarm to 8", "08:00"), ("Put my alarm at 9", "09:00")):
    assert moved(seven, words)[1] == [(f"{tomorrow_name} {clock}", "")], (words, moved(seven, words))
for words, clock in (("Move my alarm to seven tomorrow", "07:00"), ("Change my alarm to eight thirty tomorrow", "08:30")):
    said, left = moved([(alarm, {"at": "6:30 am", "day": "tomorrow"})], words)
    assert left == [(f"{tomorrow_name} {clock}", "")], (words, said, left)
assert moved(seven, f"Move my alarm at 7 to {name}")[1] == [(f"{name} 07:00", "")]
# the way speech recognition writes it changes nothing
for plain, *others in (("Take a screenshot", "Take a screenshot, Turtle.", "Um, take a screenshot", "Uh, Turtle, take a screenshot.", "So, take a screenshot", "Turtle, um, take a screenshot"),
                       ("remind me at 6 pm to buy 2 breads", "Remind me at 6 pm to buy 2 breads, Turtle.", "Okay, so, remind me at 6 pm to buy 2 breads"),
                       ("quiz me on biology", "So, quiz me on biology.", "Um, quiz me on biology, Turtle"), ("could you open notion for me", "Okay, could you open notion for me?", "Um, could you open notion for me, Turtle?"),
                       ("i have a meeting on 25 December 2030 at 3 pm", "Okay, I have a meeting on 25 December 2030 at 3 pm", "I have a meeting on 25 December 2030 at 3pm, Turtle"),
                       ("text Anna call me please", "Okay, text Anna call me please"), ("next song", "Turtle, Turtle, next song"), ("never mind", "Turtle, never mind", "Um, never mind, Turtle."),
                       ("schedule a class tomorrow from 9 am to 11 am", "Schedule a class tomorrow from 9am to 11am", "schedule a class tomorrow at 9am to 11am"),
                       ("schedule a class tomorrow from 11 to 1 pm", "schedule a class tomorrow from 11 to 1pm", "schedule a class tomorrow from eleven to one pm"),
                       ("schedule a class tomorrow between 2 and 4", "schedule a class tomorrow between two and four"),
                       ("open youtube and play Rock and Roll", "Open you tube and play Rock and Roll"), ("Move my alarm to 12 at night", "Move my alarm to twelve at night"),
                       ("Set the volume to 90%", "Set the volume to 90%, Turtle."), ("Delete that node", "Um, delete that node.", "Delete that node, Turtle"), ("Start pomodora", "So, start pomodora."),
                       ("set an alarm for 8:15 pm", "set an alarm for quarter past 8pm", "set an alarm for quarter past eight pm"), ("turn off the 5 am alarm", "turn off the five am alarm"),
                       ("Change the alarm from 7 to 8:30", "change the alarm from seven to 8:30"), ("move my alarm from 7 to 8 on friday", "move my alarm from seven to eight on friday"),
                       ("make my alarm 8 instead of 7", "make my alarm eight instead of seven"),
                       ("Change my alarm to 5:45 am", "Change my alarm to quarter to six am")):
    for other in others:
        one, two = (json.dumps(tools.quick_reply(w), sort_keys=True).lower() for w in (plain, other))
        assert one == two and one != "null", (plain, other, one, two)
for words, clock in (("one at night", "1 am"), ("ten at night", "10 pm"), ("twelve at night", "12 am"), ("seven in the evening", "7 pm"), ("five to two at night", "1:55 am"), ("twenty to eleven in the morning", "10:40 am"), ("ten to nine at night", "8:50 pm"), ("two in the afternoon", "2 pm")):
    spoken_at, written_at = does(f"Remind me at {words} to call Bob")["at"], does(f"Remind me at {clock} to call Bob")["at"]
    assert spoken_at == written_at == clock, (words, spoken_at, written_at)
# dates in words, and short names of months
for plain, *others in (("remind me on May 9 at 3 pm to call Bob", "Remind me on May ninth at 3 pm to call Bob", "remind me on the ninth of May at 3 pm to call Bob", "Remind me on 9 May at 3 pm to call Bob"),
                       ("I have a meeting on October 25 at 3 pm", "I have a meeting on October twenty-fifth at 3 pm", "I have a meeting on October twenty fifth at 3 pm", "I have a meeting on 25 Oct at 3 pm", "I have a meeting on Oct. 25th at 3 pm"),
                       ("add dentist to my calendar on 6 February at 3 pm", "add dentist to my calendar on 6 Feb at 3 pm", "add dentist to my calendar on the sixth of February at 3 pm", "add dentist to my calendar on Feb 6 at 3 pm")):
    for other in others:
        one, two = (json.dumps(tools.quick_reply(w), sort_keys=True).lower() for w in (plain, other))
        assert one == two and ("day" in one or "date\": \"20" in one), (plain, other, one, two)
for words in ("Take a note: you may first ask Bob", "Take a note: the second may be better", "Take a note: we march first", "Take a note: the first of many", "Take a note: Jan 7 is not here"):
    noted = does(words)["text"]
    assert noted == words.split(": ")[1].replace("Jan 7", "January 7"), noted
# the way people type on a phone
for plain, *others in (("turn up the volume", "turn up the volume pls", "plz turn up the volume", "turn up  the volume", "\u201cturn up the volume\u201d", "turn up the volume \U0001F600", "turn up the volume thanks", "Turn up the volume, thank you!"),
                       ("remind me tomorrow at 5 pm to call Bob", "remind me tmrw at 5pm to call Bob", "remind me tommorow at 5 pm to call Bob", "remid me tomorrow at 5 pm to call Bob"),
                       ("set a timer for 5 minutes", "set a timer for 5min", "set a timer for 5 mins pls"), ("snooze for 10 minutes", "snooze for 10min", "please snooze for ten mins"),
                       ("what's my battery", "whats my battery", "Whats my battery?"), ("don't let me forget to call Bob at 5 pm", "dont let me forget to call Bob at 5 pm", "plz dont let me forget to call Bob at 5pm"),
                       ("could you play the next song", "could u play the next song"), ("Send me the screenshot", "Send me the screenshot \U0001F600", "send me the screenshot thanks", "plz send me the screenshot"),
                       ("play some jazz on youtube", "play some jazz on youtube \U0001F600")):
    for other in others:
        one, two = (json.dumps(tools.quick_reply(w), sort_keys=True).lower() for w in (plain, other))
        assert one == two and one != "null", (plain, other, one, two)
assert does("No thanks") == does("No, thanks.") == {"type": "sleep"} and does("Add eggs to my list thanks") == does("Add eggs to my list")
for words, part in (("Remid me at 5 pm to say thanks", "say thanks"), ("Text Anna many thanks", "many thanks"), ("Text Anna see you \U0001F600", "see you \U0001F600"), ("Take a note: say thanks", "say thanks"), ("Take a note: he said \"no\"", "he said \"no\"")):
    action = does(words)
    assert (action.get("say") or action.get("text")) == part, (words, action)
# found by the third review
for words, at in (("Set an alarm for ten to seven on Friday", "6:50"), ("Wake me up at ten to seven on weekdays", "6:50"), ("Remind me at ten to three on Friday to call Bob", "2:50 pm"), ("Wake me up at five to eight every day", "7:55"),
                  ("I have a dentist appointment at ten to three on Friday", "14:50")):
    assert does(words)["at"] == at, (words, does(words))
for words, first, second in (("Remind me at 9 am on 6 Feb. Open Spotify.", "set_reminder", "open_app"), ("Set a timer for 5 min. Open Spotify.", "set_reminder", "open_app"), ("Set a timer for 5 min. open spotify", "set_reminder", "open_app"),
                             ("remind me on 6 feb at 5 pm to call bob. add milk to my list", "set_reminder", "todo")):
    _, actions = tools.quick_reply(words)
    assert [a["type"] for a in actions] == [first, second], (words, actions)
for words, part in (("Hey Turtle, text Anna I got it, thank you", "I got it, thank you"), ("Hey Turtle, take a note: tell Bob thanks", "tell Bob thanks"), ("Send Anna a message saying I lost my phone, thanks", "I lost my phone, thanks"),
                    ("Take a note: animals for the play: fox, owl, turtle", "animals for the play: fox, owl, turtle"), ("Text Anna I am late, Turtle.", "I am late"), ("Take a note: the well, not the river, Turtle.", "the well, not the river"),
                    ("Text Jan 10 minutes late", "10 minutes late"), ("Remind me at 5 pm to pay Jan 20 euros", "pay Jan 20 euros"), ("Remind me at 9 to call April first", "call April first")):
    action = does(words)
    assert (action.get("say") or action.get("text")).lower() == part.lower() and action.get("name", "x") in ("x", "anna", "jan"), (words, action)
assert does("Remind me on Jan 7 at 9 am to pay rent")["day"].endswith("-01-07") and does("I have a meeting Jan 7 at 3 pm")["date"].endswith("-01-07")
for words in ("Move my alarm from five to seven", "Move my alarm from ten to eight"):
    action = does(words)
    assert action["type"] == "reminders" and action["do"] == "move", (words, action)
for words in ("I have a class tomorrow 9am to 11am", "I have a class tomorrow 9 to 11 am", "I have a class tomorrow 9am - 11am"):
    assert (does(words)["text"], does(words)["at"]) == ("class", "09:00"), (words, does(words))
# five things the AI can't know, or answered slowly
for words, at, day in (("I need to wake up at six thirty tomorrow", "6:30", "tomorrow"), ("Get me up at 7", "7", None), ("I have to get up at 5:45 am", "5:45 am", None), ("I want to wake up at 8 on Friday", "8", "friday"), ("I must be up at 6", "6", None)):
    action = does(words)
    assert action["type"] == "set_reminder" and action["text"].startswith("Wake up") and (action["at"], action.get("day")) == (at, day), (words, action)
for words in ("I wake up at 7 every day", "Do I need to get up at 7?", "He has to get up at 7", "I had to wake up at 7", "I have to get up", "I need to get up early"):
    assert not tools.quick_reply(words) or not any(a["type"] == "set_reminder" for a in tools.quick_reply(words)[1]), words
for words in ("How much space is left on my disk?", "How much space do I have on my laptop?", "How full is my disk?", "How much storage do I have left?", "Is my disk full?"):
    assert does(words) == {"type": "disk"}, words
assert "I don't" in does("Put the laptop to sleep")["text"] and "I don't" in does("Put my computer in sleep mode")["text"] and "I don't" in does("Hibernate my laptop")["text"]
for words, span in (("What do I have this weekend?", "weekend"), ("What's happening next week?", "next_week"), ("Am I free this weekend?", "weekend"), ("Do I have anything next weekend?", "next_weekend"), ("What's happening this week?", "week"), ("What's on my calendar this weekend?", "weekend")):
    assert does(words) == {"type": "calendar", "do": "read", "span": span}, (words, does(words))
assert tools.quick_reply("What's happening next week in Oslo?") is None and tools.quick_reply("What's happening in the world?") is None
for event in agenda.events():
    agenda.remove("", only=event)
today = dt.date.today()
saturday = today + dt.timedelta(days=(5 - today.weekday()) % 7 if today.weekday() != 6 else -1)
assert agenda.read(span="weekend") == "This weekend is free." and agenda.read(span="next_weekend") == "Next weekend is free."
agenda.add("Party", saturday + dt.timedelta(days=1), "23:58"), agenda.add("Hike", saturday + dt.timedelta(days=7), "09:00"), agenda.add("School", saturday + dt.timedelta(days=9), "09:00")
assert "Party" in agenda.read(span="weekend") and "Hike" not in agenda.read(span="weekend"), agenda.read(span="weekend")
assert "Hike" in agenda.read(span="next_weekend") and "Party" not in agenda.read(span="next_weekend") and "School" not in agenda.read(span="next_weekend")
several = tools.Reminders()
several.items = []
several.add("Your pasta timer is done", minutes=9), several.add("Your timer for the pizza is done", minutes=12)
for words, left in (("How much time is left on the pizza timer?", "12 minutes"), ("How long is left on the pasta timer?", "9 minutes"), ("How long is left on my timer?", "9 minutes")):
    notes, _, _ = tools.run_actions([does(words)], several)
    assert left in notes[0], (words, notes)
for words in ("How much time is left until the exam?", "How much longer for the pizza?", "How long is left in the game?"):
    assert tools.quick_reply(words) is None, words
assert "no egg timer" in tools.run_actions([does("How long is left on the egg timer?")], several)[0][0]
# "word" and "excel" are kinds of files, but also apps
for words, apps in (("Open Word and Excel", ["word", "excel"]), ("Open Word and PowerPoint please", ["word", "powerpoint"]), ("Open Excel and Word.", ["excel", "word"]), ("Open Spotify and Excel", ["spotify", "excel"])):
    said = tools.quick_reply(words)
    assert said and [(a["type"], a.get("name")) for a in said[1]] == [("open_app", app) for app in apps], (words, said)
for words in ("Open my biology word document", "Open the salt and pepper excel file", "Open the budget excel"):
    said = tools.quick_reply(words)
    assert not said or said[1][0]["type"] == "file", (words, said)
for words, minutes in (("Snooze for 5 more minutes", 5), ("Snooze for five more minutes", 5), ("Snooze 10 more minutes", 10), ("Snooze it for another 15 minutes", 15), ("Snooze for twenty minutes", 20), ("Snooze for half an hour", 30), ("Snooze", 10)):
    action = does(words)
    assert action["type"] == "set_reminder" and action.get("snooze") and action["minutes"] == minutes, (words, action)
# several days after "for"; "twice" is not what to remind you of
for words, days in (("Set an alarm for Monday, Wednesday and Friday at 7 am", ["monday", "wednesday", "friday"]), ("Set alarms for Monday and Friday at 7 am", ["monday", "friday"])):
    said = tools.quick_reply(words)
    assert said and [(a["type"], a["day"], a["at"]) for a in said[1]] == [("set_reminder", day, "7 am") for day in days], (words, said)
for words in ("Remind me twice, at 3 pm and at 5 pm, to call Bob", "Remind me two times at 3 pm and 5 pm to call Bob"):
    said = tools.quick_reply(words)
    assert said and [(a["text"].lower(), a["at"]) for a in said[1]] == [("call bob", "3 pm"), ("call bob", "5 pm")], (words, said)
# music can't start later: say so, don't start it now
for words in ("Play music in ten minutes", "Play Queen in half an hour", "Play jazz at 8 pm", "When the timer ends play music", "Play some music when I wake up", "Put on some jazz in an hour", "At 8 pm play jazz", "Play some music after the timer"):
    assert does(words)["type"] == "answer" and "later" in does(words)["text"], (words, does(words))
for words in ("Start focus mode in an hour", "Put on silent mode at 10 pm", "Start a timer in 5 minutes", "Turn on the light at 8 pm"):
    said = tools.quick_reply(words)
    assert not said or "music" not in str(said), (words, said)
for words in ("Put on dark mode", "Put on the light", "Put on silent mode at 10 pm"):
    assert tools.quick_reply(words) is None, words
for words in ("Put on Blinding Lights", "Put on Depeche Mode", "Play When I Come Around", "Play Five Minutes Alone", "Play In the End", "Play Meet Me at Midnight", "Play After Hours", "Play music", "Play 24 hours"):
    assert does(words)["type"] == "play_music", (words, does(words))
# "all of them except one"
def left_after(words, *also):
    several.items = []
    several.add("Wake up! It's your alarm", at="7 am", repeat="daily"), several.add("Wake up! It's your alarm", at="8 am", repeat="daily"), several.add("Wake up! It's your alarm", at="9 pm", repeat="daily")
    several.add("call Bob", at="1 pm", day="tomorrow"), several.add("nothing but trouble", at="2 pm", day="tomorrow")
    notes, _, _ = tools.run_actions([does(words)], several)
    return sorted(dt.datetime.fromtimestamp(r["due"]).hour for r in several.items), notes[0]
for words, hours in (("Cancel all alarms except the 7 am one", [7, 13, 14]), ("Cancel all my alarms but not the 8 am one", [8, 13, 14]), ("Turn off all alarms except 7 am", [7, 13, 14]), ("Delete all alarms apart from my 9 pm alarm", [13, 14, 21]),
                     ("Cancel all alarms except for the 8 am alarm", [8, 13, 14]), ("Cancel my 7 am alarm but keep the 8 am one", [8, 13, 14, 21]), ("Cancel all alarms except the 5 am one", [7, 8, 13, 14, 21]),
                     ("Delete all reminders except call Bob", [7, 8, 13, 21]), ("Cancel everything except my 7 am alarm", [7, 8, 13, 14, 21]), ("Cancel my reminder about nothing but trouble", [7, 8, 13, 21])):
    got, note = left_after(words)
    assert got == hours, (words, got, note)
assert "kept" in left_after("Cancel all alarms except the 7 am one")[1].lower() and "nothing" in left_after("Cancel all alarms except the 5 am one")[1]
# holidays are days; before, "an alarm for Christmas at 8" rang the next morning
def next_date(month, day):
    this = dt.date(dt.date.today().year, month, day)
    return (this if this >= dt.date.today() else this.replace(year=this.year + 1)).isoformat()
for words, day in (("Remind me on Christmas at 10 am to call Bob", (12, 25)), ("Set an alarm for Christmas at 8 am", (12, 25)), ("Set an alarm for 8 am on Christmas Day", (12, 25)), ("Remind me on New Year's Eve at 11 pm to call Bob", (12, 31)),
                   ("Remind me at 6 pm on Halloween to buy candy", (10, 31)), ("Wake me up at 9 on New Year's Day", (1, 1)), ("Remind me on Christmas Eve at noon to wrap the gifts", (12, 24)), ("Remind me to call Bob on Valentine's Day at 9 am", (2, 14))):
    action = does(words)
    assert action["type"] == "set_reminder" and action.get("day") == next_date(*day) and "christmas" not in action["text"].lower() and "year" not in action["text"].lower(), (words, action)
for words, text in (("Remind me at 5 pm to buy gifts for Christmas", "buy gifts for Christmas"), ("Remind me tomorrow at 5 pm to plan Christmas dinner", "plan Christmas dinner")):
    action = does(words)
    assert action["text"].lower() == text.lower() and action.get("day") in (None, "tomorrow"), (words, action)
assert does("Add dinner on Christmas Eve at 6 pm to my calendar")["date"] == next_date(12, 24) and does("Add dinner on Christmas Eve at 6 pm to my calendar")["text"].lower() == "dinner"
assert does("Do I have anything on Christmas?") == {"type": "calendar", "do": "read", "date": next_date(12, 25)}
for words in ("Set an alarm for Easter at 8 am", "Set an alarm for 8 am on my birthday", "Remind me on Easter at 10 am to call Bob", "Remind me on my birthday at 9 am to call Bob"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
assert does("Set an alarm for 7 am for school")["type"] == "set_reminder"
# words about a day that Turtle doesn't understand: never simply today
for words in ("Set an alarm for the weekend at 10", "Set an alarm for next week at 7", "Set an alarm for 7 the day after Christmas", "Set an alarm at 7 for next month", "Wake me up at 7 next week", "Set an alarm for 7 on the last day of the month", "Remind me at 5 or 6 to call Bob"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
fifth = dt.date.today().replace(day=5)
fifth = fifth if fifth >= dt.date.today() else (fifth + dt.timedelta(days=31)).replace(day=5)
for words in ("Remind me the 5th at 9 am to pay rent", "Remind me on the 5th at 9 am to pay rent"):
    assert does(words) == {"type": "set_reminder", "text": "pay rent", "at": "9 am", "day": fifth.isoformat()}, (words, does(words))
assert does("Set an alarm for the 5th at 7 am")["day"] == fifth.isoformat()
assert does("Take 5 minutes off the timer") == {"type": "reminders", "do": "move", "kind": "timer", "minutes": -5}, does("Take 5 minutes off the timer")
assert does("Take ten minutes off my timer")["minutes"] == -10
said = tools.quick_reply("Reset my timer to 10 minutes")[1]
assert [a["type"] for a in said] == ["reminders", "set_reminder"] and said[0]["do"] == "cancel" and said[1]["minutes"] == 10, said
assert does("Remind me from 5 pm to 6 pm to study")["at"] == "5 pm" and does("Remind me from 5 pm to 6 pm to study")["text"] == "study until 6 pm"
assert does("Remind me at 5 pm sharp to call Bob")["text"].lower() == "call bob" and "tea" in does("Set a 5 minute timer called tea")["text"]
for words, hour in (("There is a party on Saturday at 8", "20:00"), ("Add dinner with Bob tomorrow at 9", "21:00"), ("Add an exam tomorrow at 8", "08:00"), ("Add a concert on Friday at 8:30", "20:30"), ("Add a party on Friday at 10 am", "10:00")):
    assert does(words)["at"] == hour, (words, does(words))
assert does("Add a trip from January 3 to January 6")["text"] == "trip until January 6"
# which alarm: all the ways to say it
def after(words):
    several.items = []
    several.add("Wake up! It's your alarm", at="7 am", day="tomorrow"), several.add("Wake up! It's your alarm", at="8 pm", day="tomorrow")
    several.add("Your timer is done", minutes=2), several.add("call Bob", at="1 pm", day="tomorrow")
    said = tools.quick_reply(words)
    assert said, words
    notes, _, _ = tools.run_actions(said[1], several)
    assert len([r for r in several.items if r["text"] == "call Bob"]) == 1, (words, notes)
    return sorted(dt.datetime.fromtimestamp(r["due"]).hour for r in several.items if "alarm" in r["text"]), any("timer" in r["text"] for r in several.items), " ".join(notes)
for words, hours in (("Cancel both alarms", []), ("Cancel the two alarms", []), ("Cancel alarms 7 am and 8 pm", []), ("Cancel my 7 am and 8 pm alarms", []), ("Cancel my morning alarm", [20]), ("Cancel my evening alarm", [7]), ("Cancel my earliest alarm", [20]),
                     ("Cancel the alarms I set for tomorrow", []), ("Turn my 7 am alarm off", [20]), ("Turn all my alarms off", []), ("Switch the 8 pm alarm off", [7]), ("Cancel alarms 7 am and 9 pm", [7, 20]), ("Cancel my last alarm", [7, 20]), ("Cancel my alarm", [7, 20])):
    got, timer, note = after(words)
    assert got == hours and timer, (words, got, note)
assert "cancel all alarms" in after("Cancel my alarm")[2] and "all reminders" not in after("Cancel my alarm")[2]
assert after("Turn the timer off")[1] is False
several.items = []
several.add("Wake up! It's your alarm", at="7 am"), several.add("Wake up! It's your alarm", at="8 am"), several.add("Wake up! It's your alarm", at="9 am")
assert "3" in tools.run_actions([does("Cancel both alarms")], several)[0][0] and len(several.items) == 3
# two days, said in other ways; and a day that is not understood is never dropped
for words, days in (("Remind me Mondays and Wednesdays at 8 am to run", [("weekly", "monday"), ("weekly", "wednesday")]), ("Remind me tomorrow and on Friday at 8 am to run", [(None, "tomorrow"), (None, "friday")]),
                    ("Remind me tomorrow and Friday at 8 am to run", [(None, "tomorrow"), (None, "friday")]), ("Wake me up tomorrow and on Friday at 8 am", [(None, "tomorrow"), (None, "friday")])):
    said = tools.quick_reply(words)
    assert said and [(a.get("repeat"), a["day"]) for a in said[1]] == days, (words, said)
for words in ("Remind me next week at 7 to call Bob", "Remind me this weekend at 10 to clean", "Remind me next month at 9 to pay", "Remind me the day after Christmas at 9 to call Bob", "Remind me on December 26 and 27 at 9 to call Bob",
              "Wake me up at 6:45 on school days", "Wake me up at 7 for the next three days", "Wake me up from Monday to Wednesday at 7"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
for words, text in (("Remind me at 5 pm to plan next week", "plan next week"), ("Remind me tomorrow at 5 pm to ask Anna about Friday", "ask Anna about Friday"), ("Remind me at 7 pm about the weekend", "the weekend")):
    assert does(words)["text"] == text, (words, does(words))
# small things that were kept or lost
assert does("Set a reminder for 5 pm called gym")["text"] == "gym" and does("Remind me to watch the 8 o'clock news at 7:45")["text"] == "watch the 8 o'clock news"
assert does("Take a note that says delete my alarms")["text"] == "delete my alarms" and does("Make a note saying the code is blue")["text"] == "the code is blue"
for words in ("Volume 30 brightness 50", "Volume 30, brightness 50", "Set volume to 30 brightness to 50"):
    said = tools.quick_reply(words)
    assert said and [(a["do"], a["value"]) for a in said[1]] == [("volume", 30), ("brightness", 50)], (words, said)
# a message goes to one person, and now
for words in ("Text Anna and Bob that I'm late", "Text Anna and Bob I'm late", "text anna and bob that i'm late", "Send Anna and Bob a message that I'm late", "Text Anna tomorrow at 9 happy birthday", "Text Anna at 5 pm happy birthday", "Text Anna in 10 minutes happy birthday"):
    said = tools.quick_reply(words)
    assert not said or all(a["type"] == "answer" for a in said[1]), (words, said)
for words, say in (("Text Anna that tomorrow at 9 we have class", "tomorrow at 9 we have class"), ("Text Anna and say I'm late", "I'm late"), ("Text Anna: at 5 we eat", "at 5 we eat"), ("Text Anna tomorrow is fine", "tomorrow is fine"), ("Text Anna and Bob is here too, come", None)):
    said = does(words)
    assert say is None or said.get("say") == say, (words, said)
# an alarm that you have can become a daily one
several.items = []
several.add("Wake up! It's your alarm", at="7 am")
for words in ("Make my alarm daily", "Change my 7 am alarm to every day"):
    note = tools.run_actions([does(words)], several)[0][0]
    assert several.items[0].get("repeat") == "daily" and "every day" in note and dt.datetime.fromtimestamp(several.items[0]["due"]).hour == 7, (words, note)
    several.items[0].pop("repeat")
# which task: by number, several at once, all of them
import todo
def list_after(words):
    todo.clear()
    for task in ("Buy milk", "Buy bread", "Call the bank"):
        todo.add(task)
    said = does(words)
    assert said["type"] == "todo", (words, said)
    return todo.run(said), todo.open_tasks(), len(todo.tasks())
for words, left in (("Tick off the first one", ["Buy bread", "Call the bank"]), ("Mark the second task as done", ["Buy milk", "Call the bank"]), ("Mark task 2 as done", ["Buy milk", "Call the bank"]), ("Mark all tasks as done", []), ("Mark everything as done", []),
                    ("Remove the last thing from my list", ["Buy milk", "Buy bread"]), ("Remove milk and bread from my list", ["Call the bank"]), ("Remove number 1 from my list", ["Buy bread", "Call the bank"]), ("Delete the first task", ["Buy bread", "Call the bank"]),
                    ("Delete task number 3", ["Buy milk", "Buy bread"]), ("Mark milk, bread and the bank as done", []), ("Remove everything except milk from my list", ["Buy milk"]), ("Mark everything except milk as done", ["Buy milk"]),
                    ("Remove milk and cheese from my list", ["Buy bread", "Call the bank"]), ("Mark task 7 as done", ["Buy milk", "Buy bread", "Call the bank"]), ("Remove everything except cheese from my list", ["Buy milk", "Buy bread", "Call the bank"]), ("I'm done with milk", ["Buy bread", "Call the bank"])):
    note, open_now, _ = list_after(words)
    assert open_now == left, (words, open_now, note)
assert "cheese" in list_after("Remove milk and cheese from my list")[0] and list_after("Mark everything as done")[2] == 3
todo.clear(), todo.add("Buy salt and pepper"), todo.add("Buy salt")
assert "Salt and pepper" in todo.run(does("Remove salt and pepper from my list")).replace("Buy salt", "Salt") and todo.open_tasks() == ["Buy salt"]
todo.clear()
assert does("Put milk back on my list")["text"] == "milk" and does("Add a task call mom tomorrow") == {"type": "todo", "do": "add", "text": "call mom tomorrow"}
for words in ("Add milk to the shopping list and eggs to the to-do list", "Mark bread as not done", "I'm done with school", "Dim the screen in 5 minutes", "Set brightness to 40 at 10 pm", "Set the volume to 20 in 10 minutes", "Turn on silent mode at 10 pm", "Mute in 5 minutes"):
    said = tools.quick_reply(words)
    assert said is None or not said[1] or said[1][0]["type"] == "answer", (words, said)
import memory
assert "Not" not in str(tools.quick_reply("My name is not Alex")) and "Not" not in str(tools.quick_reply("I'm called nothing special"))
assert [does(f"Keyboard brightness {n}")["value"] for n in (0, 1, 2, 3, 100)] == [0, 1, 2, 3, 3]
# "this page" and "it" are not the words themselves
for words in ("Translate this page to English", "Translate this text to Spanish", "Translate this to Spanish"):
    assert does(words)["type"] == "copied" and does(words)["do"] == "translate", (words, does(words))
assert does("Translate this is my house to Spanish")["text"] == "this is my house"
for words in ("Google it", "Google that", "Search for it on Google"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
assert does("Google it crowd")["query"] == "it crowd"
# "it" is no task, "make sure" makes no event
for words in ("I don't want to forget the milk, add it to my list", "Add it to my list", "Put that on my to-do list"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
assert does("Add it book to my list")["text"] == "it book"
for words in ("Please make sure that I don't forget to call mom at 5 pm", "Make sure I don't forget to call mom at 5 pm", "Notify me at 5 pm to call mom", "Alert me at 5 pm to call mom", "Nudge me at 5 pm to call mom", "Make sure to remind me at 5 pm to call mom"):
    action = does(words)
    assert (action["type"], action.get("text"), action.get("at")) == ("set_reminder", "call mom", "5 pm"), (words, action)
assert tools.quick_reply("Make sure the meeting is at 5") is None and tools.quick_reply("Alert me when it rains") is None
# found by the review
for words, hours in (("Cancel my alarms except the 7 am one", [7, 13, 14]), ("Cancel alarms except the 7 am one", [7, 13, 14]), ("Delete my reminders except call Bob", [7, 8, 13, 21]), ("Cancel my alarms but keep the 8 am one", [8, 13, 14])):
    got, note = left_after(words)
    assert got == hours, (words, got, note)
several.items = []
several.add("Wake up! It's your alarm", at="7 am", day="tomorrow"), several.add("call Bob", at="1 pm", day="tomorrow")
note = tools.run_actions([does("Cancel all reminders except my alarm")], several)[0][0]
assert ["alarm" in r["text"] for r in several.items] == [True], note
def fresh(*made):
    several.items = []
    for text, at in made:
        several.add(text, at=at, day="tomorrow")
ALARM = "Wake up! It's your alarm"
for made, words, left in (([(ALARM, "7 am"), (ALARM, "8 am")], "Cancel my alarms at two", 2), ([(ALARM, "7 am"), (ALARM, "8 am"), (ALARM, "9 am")], "Cancel my next two alarms", 3), ([(ALARM, "7 am"), (ALARM, "8 am")], "Cancel my two alarms", 0),
                          ([(ALARM, "7 am"), ("call Bob", "1 pm"), ("eat", "2 pm")], "Cancel both reminders", 1), ([(ALARM, "7 am"), ("call Bob", "1 pm")], "Cancel both reminders", 2)):
    fresh(*made)
    note = tools.run_actions([does(words)], several)[0][0]
    assert len(several.items) == left, (words, note, several.items)
for words in ("Remind me to call Bob next week at 7", "Remind me to pay rent next month at 9", "Next week at 7 remind me to call Bob", "This weekend at 10 remind me to clean", "Remind me next week at 7 about the dentist", "Next week remind me at 7 to call Bob"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
for words in ("Wake me up for Christmas at 8 am", "Set an alarm for 8 am for Christmas"):
    assert does(words)["day"] == next_date(12, 25), words
assert does("Set an alarm on Friday at 7 am for Christmas shopping")["day"] == "friday"
assert does("My bus leaves next week, remind me at 5 pm to study")["text"] == "study"
for words in ("Text mom and dad I'm late", "text anna and bob i'm late", "Text Anna, Bob and Carl that I'm late", "Text mom and dad happy birthday"):
    assert does(words)["type"] == "answer", (words, does(words))
for words, say in (("Text mom and I love you", None), ("Text Anna bread and butter", "bread and butter"), ("Text Anna, I'm late and tired", "I'm late and tired")):
    assert say is None or does(words)["say"] == say, (words, does(words))
for words, hour in (("Add a meeting about the party tomorrow at 9", "09:00"), ("Add a party planning meeting on Friday at 10", "10:00"), ("Add a birthday party on Saturday at 11", "11:00"), ("Add a birthday party on Saturday at 8", "20:00")):
    assert does(words)["at"] == hour, (words, does(words))
for words in ("Play music tomorrow", "Play music later", "Play music at noon", "Play music at eight", "Play some jazz tomorrow"):
    assert does(words)["type"] == "answer", (words, does(words))
assert does("Play See You Tomorrow")["type"] == "play_music" and does("Play See You Later")["type"] == "play_music"
assert (does("Remind me from 9 to 10 pm to study")["at"], does("Remind me from 11 to 1 pm to study")["at"]) == ("9 pm", "11 am")
for words in ("How long until my next alarm?", "How long until my morning alarm?"):
    assert "no" not in str(tools.quick_reply(words)).lower().split() and (tools.quick_reply(words) is None or "what" not in does(words)), words
for words, minutes in (("Add 5 minutes to my pizza timer", 5), ("Take 5 minutes off my pizza timer", -5)):
    several.items = []
    several.add("Your pizza timer is done", minutes=20), several.add("Your timer is done", minutes=30)
    tools.run_actions([does(words)], several)
    left = {r["text"]: round((r["due"] - tools.time.time()) / 60) for r in several.items}
    assert left == {"Your pizza timer is done": 20 + minutes, "Your timer is done": 30}, (words, left)
# a mode on weekdays; and focus mode, said in full
for words, repeat in (("Start work mode every weekday at 8 am", "weekdays"), ("Start work mode on weekdays at 8 am", "weekdays"), ("Start work mode at 8 am every weekday", "weekdays"), ("Start work mode every weekend at 8 am", "weekends"), ("Start work mode every day at 8 am", None)):
    action = does(words)
    assert (action["type"], action["at"], action.get("repeat")) == ("routine_timer", "08:00", repeat), (words, action)
several.items = []
note = tools.run_actions([does("Start work mode on weekdays at 8 am")], several)[0][0]
assert several.items[0]["repeat"] == "weekdays" and dt.datetime.fromtimestamp(several.items[0]["due"]).weekday() < 5 and "every weekday" in note, (note, several.items)
for words in ("Start work mode every Monday at 8 am", "Start work mode at 8 am", "Start work mode tomorrow at 8 am"):
    assert does(words)["type"] == "answer" and "every day" in does(words)["text"], (words, does(words))
for words, minutes in (("Start focus mode", 25), ("Start focus mode for 25 minutes", 25), ("Start a focus session of one hour", 60), ("Start focus mode for 45 minutes", 45), ("Start focus mode for an hour and a half", 90), ("Focus for one hour", 60)):
    assert does(words) == {"type": "focus", "minutes": minutes}, (words, tools.quick_reply(words))
assert tools.quick_reply("Start focus mode at 5 pm") is None and tools.quick_reply("Start focus mode tomorrow at 9") is None
# found by the second review
for words, text in (("Wake me up at 7 am to pack for Christmas", None), ("Set an alarm at 5 pm to buy gifts for Christmas", None), ("Remind me to buy a cake for Anna's birthday at 5 pm", "buy a cake for Anna's birthday")):
    assert "day" not in does(words) and (text is None or does(words)["text"] == text), (words, does(words))
for words in ("On my birthday at 9 remind me to call Mom", "On Easter at 10 remind me to call Mom", "In two months at 9 remind me to pay", "Remind me to call Mom on my birthday at 9", "Remind me to pay rent at the end of the month at 9"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
def tasks_after(words, *start):
    todo.clear()
    for task in start:
        todo.add(task)
    note = todo.run(does(words))
    return todo.open_tasks()
milk = ("Buy milk", "Return the milk bottles", "Call Bob")
assert tasks_after("Remove everything except milk from my list", *milk) == ["Buy milk", "Return the milk bottles"]
two = ("Buy 2 breads", "Call Bob", "Buy two tickets")
for words, left in (("Remove task two from my list", [two[0], two[2]]), ("Remove task 1 and 2 from my list", [two[2]]), ("Remove tasks one and two from my list", [two[2]]), ("Remove the first and the last task from my list", [two[1]]), ("Remove the first and second one from my list", [two[2]])):
    assert tasks_after(words, *two) == left, (words, todo.open_tasks())
todo.clear()
for words in ("Text mom and dad dinner is ready", "Text mom and dad come home", "Text mom and my brother I'm late", "Text Anna, Bob and Carl I'm late", "Text Anna at five happy birthday", "Text Anna & Bob hi"):
    assert does(words)["type"] == "answer", (words, does(words))
assert does("Text Anna and say hi")["say"] == "hi" and does("Text Anna happy birthday and good luck")["say"] == "happy birthday and good luck"
several.items = []
several.add(ALARM, at="7 am", repeat="daily")
note = tools.run_actions([does("Cancel my alarm except on Friday")], several)[0][0]
assert len(several.items) == 1 and "one day" in note, note
for words, left in (("Cancel my alarms for two", 2), ("Cancel the two o'clock alarms", 2), ("Cancel both my alarms", 0), ("Cancel both of my alarms", 0)):
    fresh((ALARM, "7 am"), (ALARM, "8 am"))
    note = tools.run_actions([does(words)], several)[0][0]
    assert len(several.items) == left, (words, note)
fresh((ALARM, "7 am"), ("call Bob", "1 pm"), ("call both kids", "2 pm"))
note = tools.run_actions([does("Cancel my alarms but keep my reminders")], several)[0][0]
assert [r["text"] for r in several.items] == ["call Bob", "call both kids"], note
note = tools.run_actions([does("Cancel the reminder to call both kids")], several)[0][0]
assert [r["text"] for r in several.items] == ["call Bob"], note
for words in ("Play music tomorrow morning", "Play music tonight", "Tomorrow play music", "Play music at half past eight", "Tomorrow morning play some jazz"):
    assert does(words)["type"] == "answer", (words, does(words))
assert tools.quick_reply("Dim the screen at 10") is None and tools.quick_reply("Set the volume to 20 at 10") is None and does("Set the brightness at 10")["value"] == 10 and does("Volume at 30")["value"] == 30
for words, hour in (("Add a meeting about dinner tomorrow at 9", "09:00"), ("Add a car show to my calendar on Saturday at 9", "09:00"), ("Add a dinner tomorrow at 9", "21:00"), ("Add Anna's birthday party tomorrow at 8", "20:00")):
    assert does(words)["at"] == hour, (words, does(words))
several.items = []
several.add("Your green tea timer is done", minutes=20)
tools.run_actions([does("Add 5 minutes to my green tea timer")], several)
assert len(several.items) == 1 and round((several.items[0]["due"] - tools.time.time()) / 60) == 25
# many days in one long text must not take forever
import time
begin = time.time()
tools.quick_reply("Cancel my reminder " + "cancel my reminder for monday and every monday " * 80)
assert time.time() - begin < 5
# what an AI may write as a day or a repeat
def by_ai(**when):
    several.items = []
    note = tools.run_actions([{"type": "set_reminder", "text": "eat", **when}], several)[0][0]
    return [(dt.date.fromtimestamp(r["due"]), r.get("repeat")) for r in several.items], note
xmas = dt.date.fromisoformat(next_date(12, 25))
for day in ("christmas", "Christmas Day", "on christmas"):
    assert by_ai(at="09:00", day=day)[0] == [(xmas, None)] or dt.date.today() == xmas, day
for day, number in (("fri", 4), ("Mon", 0), ("Friday", 4)):
    assert by_ai(at="09:00", day=day)[0][0][0].weekday() == number, day
made, note = by_ai(at="09:00", day="every friday")
assert made[0][0].weekday() == 4 and made[0][1] == "weekly", (made, note)
for repeat, kept in (("every weekday", "weekdays"), ("every day", "daily"), ("everyday", "daily"), ("weekday", "weekdays"), ("weekend", "weekends"), ("every week", "weekly"), ("Daily", "daily"), ("none", None), ("no", None), ("once", None), ("false", None)):
    made, note = by_ai(at="09:00", repeat=repeat)
    assert made[0][1] == kept and "only once" not in note, (repeat, made, note)
for repeat in ("monthly", "hourly", "yearly"):
    assert "only once" in by_ai(at="09:00", repeat=repeat)[1], repeat
assert by_ai(at="09:00", day="weekdays")[0][0][1] == "weekdays" and by_ai(at="09:00", day="daily")[0][0][1] == "daily"
assert not by_ai(at="09:00", day="next week")[0]
def event_by_ai(**when):
    for event in agenda.events():
        agenda.remove("", only=event)
    note = tools.run_actions([{"type": "calendar", "do": "add", "text": "Dentist", **when}], several)[0][0]
    return [(e["date"], e["time"]) for e in agenda.events()], note
tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
for when, saved in (({"date": "25 December", "at": "23:58"}, (next_date(12, 25), "23:58")), ({"date": "christmas"}, (next_date(12, 25), "")), ({"date": "tomorrow", "at": "9 am"}, (tomorrow, "09:00")), ({"date": tomorrow, "at": "3 pm"}, (tomorrow, "15:00")), ({"date": "tomorrow", "at": "noon"}, (tomorrow, "12:00"))):
    assert event_by_ai(**when)[0] == [saved], (when, event_by_ai(**when))
for when in ({"date": "next week", "at": "15:00"}, {"date": "2026-13-45", "at": "15:00"}, {"date": "soon"}, {"date": "next week"}):
    assert event_by_ai(**when)[0] == [] and "Which day" in event_by_ai(**when)[1], (when, event_by_ai(**when))
assert len(event_by_ai(at="15:00")[0]) == 1
# "cancel it and set one for 8"; "my alarm and my reminder"
for words, new in (("Cancel the 7 am alarm and set one for 8 am", "8 am"), ("Cancel my 7 am alarm and set a new one for 8 am", "8 am"), ("Cancel my 7 am alarm and set another one for 8 am tomorrow", "8 am"), ("Cancel the 7 am alarm, then make a new one for 8 am", "8 am")):
    said = tools.quick_reply(words)
    assert said and [a["type"] for a in said[1]] == ["reminders", "set_reminder"] and said[1][1]["at"] == new and said[1][1]["text"].startswith("Wake up"), (words, said)
said = tools.quick_reply("Cancel my timer and set a new one for 10 minutes")
assert said and said[1][1].get("timer") and said[1][1]["minutes"] == 10, said
for words, left in (("Cancel my alarm and my reminder", ["Your timer is done"]), ("Cancel my alarm and my timer", ["call Bob"]), ("Cancel the alarm and the timer", ["call Bob"])):
    fresh((ALARM, "7 am"), ("call Bob", "1 pm"))
    several.add("Your timer is done", minutes=20)
    notes = tools.run_actions(tools.quick_reply(words)[1], several)[0]
    assert [r["text"] for r in several.items] == left, (words, notes, several.items)
assert does("Open Notion and start focus mode for 45 minutes") == {"type": "open_app", "name": "notion"} and tools.quick_reply("Open Notion and start focus mode for 45 minutes")[1][1]["minutes"] == 45
# how the hearing model may write it
for words, at in (("Remind me at five-thirty to call Bob", "5:30"), ("Set an alarm for seven-fifteen", "7:15"), ("Set an alarm for seven-thirty a.m.", "7:30 am"), ("Set an alarm for 7-30.", "7:30"), ("Set an alarm for 7, 30.", "7:30"), ("Set an alarm for 730.", "7:30"),
                  ("Set an alarm for 0700", "07:00"), ("Wake me up at 645", "6:45"), ("Remind me at half-past five to call Bob", "5:30"), ("Said an alarm for 7", "7"), ("Set an alarm four 7.", "7"), ("Reminds me at 5 p.m. to call Bob.", "5 pm"), ("Remained me at 5 p.m. to call Bob.", "5 pm")):
    action = does(words)
    said = (at,) if at[-1] == "m" else (at, at + " am", at + " pm")          # without am or pm it is the next one, so it depends on the hour
    assert action["type"] == "set_reminder" and action["at"] in said and action["text"] in ("call Bob", "call bob", ALARM), (words, action)
for words, action in (("Open up Spotify.", {"type": "open_app", "name": "spotify"}), ("Volume to 30 per cent.", {"type": "laptop", "do": "volume", "value": 30}), ("Set the volume 2 30.", {"type": "laptop", "do": "volume", "value": 30}), ("Lock my lap top.", {"type": "laptop", "do": "lock"}),
                      ("Look the laptop.", {"type": "laptop", "do": "lock"}), ("Add milk to my to-do-list.", {"type": "todo", "do": "add", "text": "milk"}), ("Add milk to my 2-do list.", {"type": "todo", "do": "add", "text": "milk"}), ('Add "milk" to my list.', {"type": "todo", "do": "add", "text": "milk"}),
                      ('Play "Bohemian Rhapsody".', {"type": "play_music", "query": "bohemian rhapsody", "app": "spotify"}), ("Play: Bohemian Rhapsody.", {"type": "play_music", "query": "bohemian rhapsody", "app": "spotify"})):
    assert does(words) == action, (words, does(words))
for words in ("Set an alarm for 7, 30 minutes before school", "Look at the laptop", "Set a timer for 730 seconds", "Remind me to take 2-3 pills at 5 pm", "Remind me at 5 pm to pay 730 dollars", "Remind me at 5 pm to read pages 7-30"):
    said = tools.quick_reply(words)
    assert not said or "7:30" not in str(said) and "lock" not in str(said), (words, said)
# the name before the word "reminder"; repeats that Turtle doesn't have
for words, text in (("call mom reminder at 6 pm", "call mom"), ("Dentist reminder at 6 pm", "dentist"), ("Set a homework reminder for tomorrow at 6 pm", "homework"), ("Set a water the plants reminder for 6 pm", "water the plants"),
                    ("Set a reminder at 6 pm", "Your reminder"), ("Set another reminder at 6 pm", "Your reminder"), ("Set a new reminder at 6 pm", "Your reminder"), ("I need a reminder at 6 pm", "Your reminder"), ("Reminder at 6 pm", "Your reminder"),
                    ("Set a daily reminder at 6 pm", "Your reminder"), ("Set a reminder at 6 pm to call Bob", "call Bob"), ("Can you set a reminder at 6 pm", "Your reminder"), ("Give me a reminder at 6 pm", "Your reminder"), ("Please set me a quick reminder at 6 pm", "Your reminder")):
    assert does(words)["text"].lower() == text.lower() and "6 pm" in does(words)["at"], (words, does(words))
for words in ("Remind me every first Monday at 9 to pay", "Remind me every last Friday at 5 to pay", "Remind me every second Tuesday at 5 pm to swim", "Remind me every day at 8 am to take my pills until Friday", "Remind me every Monday until June at 5 to run"):
    assert does(words)["type"] == "answer", (words, does(words))
assert does("Remind me every day at 9 pm to read until I sleep")["repeat"] == "daily" and does("Remind me on Friday at 5 pm to work until Monday")["type"] == "set_reminder"
# "move call mom to tomorrow" may mean the reminder
def after_move(words, *start):
    fresh(*start)
    for event in agenda.events():
        agenda.remove("", only=event)
    note = tools.run_actions(tools.quick_reply(words)[1], several)[0][0]
    return [(r["text"], dt.datetime.fromtimestamp(r["due"])) for r in several.items], note
items, note = after_move("Move call mom to tomorrow", ("call mom", "1 pm"), (ALARM, "7 am"))
assert dict(items)["call mom"].date() == dt.date.today() + dt.timedelta(days=1) and dict(items)["call mom"].hour == 13, (items, note)
items, note = after_move("Change call mom to 6", ("call mom", "1 pm"), (ALARM, "7 am"))
assert dict(items)["call mom"].hour in (6, 18) and "calendar" not in note, (items, note)
for words in ("Move call dad to tomorrow", "Move the dentist to tomorrow"):
    items, note = after_move(words, ("call mom", "1 pm"), (ALARM, "7 am"))
    assert dict(items)["call mom"].hour == 13 and dict(items)[ALARM].hour == 7 and "can't find" in note, (words, items, note)
# "this" is no note, "in Notion" is no note, "my notes" are no files
for words in ("Make a note of this", "Make a note of that", "Take a note of it", "Take a note in Notion", "Search my notes for code"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
assert does("Take a note of the code 5512")["text"] and does("Take a note in Notion we plan the trip")["text"] and does("Search my files for notes")["type"] == "file"
for words in ("Remember this", "Remember that", "Please remember it", "Don't forget that", "Remember this one", "Remember that please", "Remember everything", "Remember what I said"):
    known = memory.describe()
    assert tools.quick_reply(words) is None and memory.describe() == known, (words, memory.describe())
# Turtle types, and leaves Enter to you
import pc
typed, kept = [], pc.type_text
pc.type_text = lambda words: typed.append(words) or ""
for words, text, told in (("Type hello and press enter", "hello", True), ("Type hello, then hit Enter.", "hello", True), ("Type I'm late and press enter", "I'm late", True), ("Type hello", "hello", False), ("Type I press enter", "I press enter", False)):
    typed.clear()
    note = tools.run_actions([does(words)], several)[0]
    assert typed == [text] and bool(note) == told, (words, typed, note)
pc.type_text = kept
# an alarm keeps its name
for words, called in (("Set an alarm at 7 called gym", "gym "), ("Set an alarm for the gym at 7", "gym "), ("Set an alarm for 7 for the gym", "gym "), ("Set a gym alarm for 7", "gym "), ("Set an alarm for work at 7 tomorrow", "work "), ("Set a football practice alarm for 7 pm", "football practice "), ("Set an alarm for my English class at 9", "english class "),
                    ("Set an alarm for 7", ""), ("Set a new alarm for 7", ""), ("Set another alarm for 7", ""), ("Set a loud alarm for 7", ""), ("Set an early alarm for 5", ""), ("Set a daily alarm for 7", ""), ("Set a morning alarm for 7", ""), ("Set an alarm with music at 7", ""), ("Set an alarm for 7 for me", ""), ("Set an alarm for me at 7", ""),
                    ("Set my alarm for 7 please", ""), ("I need an alarm at 7", ""), ("Can you set an alarm for 7", ""), ("Set the alarm for about 7", ""), ("Set an alarm for tomorrow at 7", ""), ("Set an alarm for 7 sharp", ""), ("Alarm for 7", ""), ("Give me an alarm at 7", ""), ("I have an exam so set an alarm for 7", ""), ("Set a second alarm for 7", ""), ("Set a one time alarm for 7", ""), ("Set an alarm clock for 7", "")):
    assert does(words)["text"] == f"Wake up! It's your {called}alarm", (words, does(words))
several.items = []
for words in ("Set a gym alarm for 7 am tomorrow", "Set an alarm for 8 am tomorrow"):
    tools.run_actions([does(words)], several)
note = tools.run_actions([does("Cancel my gym alarm")], several)[0][0]
assert [r["text"] for r in several.items] == [ALARM], (note, several.items)
assert does("Set a timer for half a minute")["minutes"] == 0.5 and does("Set a timer for half an hour")["minutes"] == 30 and does("Set a half minute timer")["minutes"] == 0.5
for words in ("Set a timer for 5 to 10 minutes", "Set a timer for 5-10 minutes", "Set three alarms for 7", "Set 2 alarms at 7 am"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
# more ways to steer the music
for words, key in (("Play something else", "next"), ("Play a different song", "next"), ("Play another song", "next"), ("Another song please", "next"), ("Change the song", "next"), ("Play the previous one", "previous"), ("Play the last song again", "previous"), ("Turn the music off", "play_pause_off"), ("Music off", "play_pause_off"),
                   ("Music louder", "volume_up"), ("Make the music louder", "volume_up"), ("Make the music quieter", "volume_down"), ("Next song", "next"), ("Last song", "previous")):
    assert does(words) == {"type": "media", "key": key}, (words, does(words))
for words, value in (("Turn the music up to 50", 50), ("Turn it up to 50", 50), ("Turn it down to 20 percent", 20), ("Set the music volume to 50", 50), ("Turn the volume down to 10%", 10)):
    assert does(words) == {"type": "laptop", "do": "volume", "value": value}, (words, does(words))
for words, query in (("Play music at volume 20", ""), ("Play Queen at volume 20", "queen")):
    said = tools.quick_reply(words)[1]
    assert [a["type"] for a in said] == ["play_music", "laptop"] and said[0]["query"] == query and said[1]["value"] == 20, (words, said)
for words in ("Another one", "Something else", "Anything else", "Another one please"):        # after a joke this means a joke: the AI knows
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
for words in ("Play Something Else Entirely by Bob", "Play Another Love", "Play Another One Bites the Dust", "Play Another Day in Paradise", "Play Last Christmas"):
    assert does(words)["type"] == "play_music", (words, does(words))
# what the last review found: turning off never sets, and an end or a month is never dropped
for words, what in (("Turn off my 10 minute timer", "10 minute"), ("Turn my 10 minute timer off", "10 minute"), ("Turn off my reminder at 6 pm", "6 pm"), ("Turn off the pasta timer", "pasta"), ("Switch the pasta timer off please", "pasta")):
    action = tools.quick_reply(words)[1][0]
    assert action["type"] == "reminders" and action["do"] == "cancel" and what in f"{action}", (words, action)
for words in ("Send me a reminder at 6 pm", "Schedule a reminder for 6 pm", "Hey set a reminder for 6 pm", "Hey remind me at 6 pm", "Okay remind me at 6 pm"):
    assert does(words)["text"] == "Your reminder", (words, does(words))
for words, minutes in (("Two and a half minute timer", 2.5), ("I need a two and a half minute timer", 2.5), ("Set a two and a half minute timer", 2.5), ("Set a half minute timer", 0.5), ("Set a timer for one and a half minutes", 1.5)):
    assert does(words)["minutes"] == minutes, (words, tools.quick_reply(words))
for words in ("Set a timer for five to ten minutes", "Remind me in five to ten minutes to check the oven", "Set two alarms for seven", "Set three alarms for 7 tomorrow", "Set three alarms for 7 and 8", "In January remind me at 9 to renew my passport", "Remind me in January to renew my passport at 9",
              "Remind me on the first Monday of January at 9 to pay rent"):
    assert tools.quick_reply(words) is None, (words, tools.quick_reply(words))
assert [a["at"] for a in tools.quick_reply("Set two alarms for 7 and 8")[1]] == ["7", "8"], tools.quick_reply("Set two alarms for 7 and 8")
for end in ("until the 5th", "until 25 December", "until the 25th of December", "until Christmas", "for 2 weeks", "for five days"):
    said = tools.quick_reply(f"Remind me every day at 8 am to take my pills {end}")
    assert "can't end" in said[1][0]["text"], (end, said)
assert "can't end" in tools.quick_reply("Remind me every day at 8 am for the next 5 days to take my pills")[1][0]["text"]
for words, text in (("Remind me at 9 to book the trip in January", "book the trip in January"), ("Remind me every day at 8 am to study for 2 hours", "study for 2 hours"), ("Remind me at 5 to wait until the 3rd of May", "wait until the 3rd of May")):
    assert does(words)["text"] == text, (words, does(words))
late = tools.Reminders(config.DATA_DIR / "late.json")
late.items = []
late.add("water the plants", at="09:00", repeat="every monday")
assert late.items[0]["repeat"] == "weekly" and dt.datetime.fromtimestamp(late.items[0]["due"]).weekday() == 0, late.items
assert "only once" in late.add("feed the cat", at="09:00", repeat="every 3 days")
assert "only once" not in late.add("feed the dog", at="09:00", repeat="none")
before = len(late.items)
assert "one day" in late.add("gym", at="09:00", day="monday and friday") and len(late.items) == before
late.items = []
late.add("print slides for the meeting", at="8 pm", day="tomorrow")
due = late.items[0]["due"]
agenda.run({"type": "calendar", "do": "move", "text": "my meeting", "day": "friday", "at": ""}, late)
assert late.items[0]["due"] == due, late.items
assert does("Schedule a dentist reminder for 5 pm")["type"] == "set_reminder" and "dentist" in does("Schedule a dentist reminder for 5 pm")["text"], does("Schedule a dentist reminder for 5 pm")
print("last review: ok")

# typed on the phone in small letters: a full stop ends a wish there too
for written in ("Take a note: buy paint. Set a timer for 5 minutes", "Text Anna I'm late. Take a screenshot and send it to me", "Remember that I like tea. Set a timer for 5 minutes.",
                "Remind me at 5 to call Bob. Add milk to my list", "Text Anna I met Dr. Smith today", "Take a note: ask Dr. Smith about it"):
    one, two = (json.dumps(tools.quick_reply(w), sort_keys=True).lower() for w in (written, written.lower()))
    assert one == two, (written, one, two)
assert "bare" not in does("Reschedule my meeting to 11:30am")
store_text = json.dumps(tools.quick_reply("Take a note: the hero is called Turtle"))
assert "Turtle" in store_text and "So" in json.dumps(tools.quick_reply("Take a note: So, that was it"))
# a weekly one stays on its day, also when that day is today and the new time has passed
r = tools.Reminders(config.DATA_DIR / "all_the_way.json")
if 1 <= dt.datetime.now().hour < 23:
    r.items = [{"text": alarm, "due": dt.datetime.combine(today, dt.time(23, 30)).timestamp(), "repeat": "weekly", "clock": "23:30"}]
    r.move("alarm", "", "12:05 am")
    rings = dt.datetime.fromtimestamp(r.items[0]["due"])
    assert rings.date() == today + dt.timedelta(days=7) and f"{rings:%H:%M}" == "00:05", rings
# one that rings every day is not silently moved to one day, or changed for good without saying so
said, left = moved([daily], f"Move my alarm to {name}")
assert left[0][0].endswith("07:00") and left[0][1] == "daily" and "every day" in said and "it's now" not in said, (said, left)
said, left = moved([daily], "Move my alarm to 8 tomorrow")
assert left[0][0].endswith("07:00") and "every day" in said, (said, left)
said, left = moved([daily], "Move my alarm to 8")
assert left[0][0].endswith("08:00") and "every day" in said, (said, left)
said, left = moved([trash], f"Move my trash reminder to {day_after}")
assert left == [(f"{day_after} 18:00", "weekly")] and "every week" in said, (said, left)

# what is part of the name stays in the name
for words, name in (("Add parents evening to my calendar tomorrow at 7 pm", "Parents evening"), ("Put movie night in my calendar tomorrow at 8 pm", "Movie night"), ("Add dinner tomorrow evening at 8 to my calendar", "Dinner"),
                    ("Add a morning run to my calendar on Friday at 7", "Morning run"), ("Add gym on Friday evening to my calendar", "Gym"), ("Add gym on Friday at 7 in the evening to my calendar", "Gym"),
                    ("Add yoga this evening at 11 to my calendar", "Yoga")):
    text = (does(words) or {}).get("text", "")
    assert re.sub(r"^(?:a|an|the) ", "", text, flags=re.I).capitalize() == name, (words, does(words))

# questions about what is really in the calendar are answered at once
import store  # noqa: E402

store.write_json(agenda._file(), [])
agenda.add("concert", today + dt.timedelta(days=2), "19:00"), agenda.add("car service", today + dt.timedelta(days=4), "10:00"), agenda.add("dentist", today + dt.timedelta(days=5), "15:00")
for words, part in (("When is the concert?", "7 PM"), ("What time is my car service?", "10 AM"), ("What day is the car service?", "10 AM"), ("When does the concert start?", "7 PM"),
                    ("What's my next event?", "oncert"), ("What is my next dentist?", "3 PM"), ("When is my next appointment?", "oncert"), (f"What am I doing on {today + dt.timedelta(days=2):%A}?", "oncert")):
    action = does(words)
    assert action and action["type"] == "calendar" and part in agenda.run(action), (words, action)
store.write_json(agenda._file(), [{"text": "Meeting", "date": today.isoformat(), "time": "00:00"}, {"text": "Meeting", "date": (today + dt.timedelta(days=1)).isoformat(), "time": "10:00"}])
assert "10 AM" in agenda.run(does("What is my next meeting?")), agenda.run(does("What is my next meeting?"))
store.write_json(agenda._file(), agenda.events()[:1])
assert "eeting" in agenda.run(does("When is the meeting?"))
store.write_json(agenda._file(), [])
agenda.add("concert", today + dt.timedelta(days=2), "19:00"), agenda.add("car service", today + dt.timedelta(days=4), "10:00"), agenda.add("dentist", today + dt.timedelta(days=5), "15:00")
for words in ("When is the football match?", "What is my next step?", "What time is the news?", "When is Christmas?", "What day is my birthday?", "Cancel the subscription", "Cancel the concert tickets order", "When does the shop open?"):
    assert (does(words) or {}).get("type") != "calendar", (words, does(words))
import brain  # noqa: E402

assert brain.from_phone(does("When is the concert?")) and not brain.from_phone(does("Cancel the car service"))       # the phone may read the calendar, not empty it
assert does("Cancel the car service")["do"] == "remove" and "ar service" in agenda.run(does("Cancel the car service")) and sorted(e["text"] for e in agenda.events()) == ["Concert", "Dentist"]
store.write_json(agenda._file(), [])

import memory  # noqa: E402
memory.forget_all()
r = tools.Reminders(config.DATA_DIR / "all_the_way.json")
r.items = []
tools.run_actions(tools.quick_reply("Don't forget to remind me on Monday and Tuesday at 9 am to train")[1], r)
assert sorted(dt.datetime.fromtimestamp(x["due"]).weekday() for x in r.items) == [0, 1] and {x["text"] for x in r.items} == {"train"}, r.items
assert does("Forget Telegram contact Anna please") == does("Forget Telegram contact Anna")
tools.quick_reply("Remember that my alarm goes off on Monday and Tuesday")
assert len(memory.load()["facts"]) == 1, memory.load()["facts"]
memory.forget_all()
assert does("Make a note: always say please")["text"] == "always say please" and does("Add a note: ask Bob please")["text"] == "ask Bob please"
said = does("Call my phone and say call me back please")
assert said is None or "please" in str(said), said

# "please" changes nothing, except in your own words
for words in ("Cancel my alarm", "What's the date", "Add milk to my list", "What's on my list", "Read my notes", "Tell me a joke", "Flip a coin", "What is 7 times 8", "Start a pomodoro", "Open my downloads", "What are my reminders", "Snooze", "Volume 30"):
    for polite in (f"{words} please", f"{words}, please.", f"Please {words[0].lower()}{words[1:]}"):
        assert tools.quick_reply(words) and tools.quick_reply(polite) == tools.quick_reply(words), (polite, tools.quick_reply(polite))
assert does("Take a note: say please")["text"] == "say please" and does("Text Anna call me please")["say"] == "call me please"
for words, own in (("Mute and text Anna call me please", "call me please"), ("Open YouTube and take a note: say please", "say please")):
    got = tools.quick_reply(words)
    assert got is None or not got[1] or own in [a.get("say") or a.get("text") for a in got[1]], (words, got)
assert does("Type yes please")["text"] == "yes please" and does("Play Please Please Please")["query"] == "please please please"
assert does("Play Please Please Me")["query"] == "please please me" and does("Please play some jazz please")["query"] == does("Can you play some jazz for me")["query"] == "some jazz"
got = tools.quick_reply("Turn off the keyboard light, cancel my alarm and flip a coin please")[1]
assert [a["type"] for a in got] == ["laptop", "reminders", "fun"], got

# several days in one sentence: one alarm or reminder for each of them
for words, days, repeat in (("Set an alarm for 7 am on Monday and Tuesday", ["monday", "tuesday"], None), ("Wake me up at 7 am on Monday, Wednesday and Friday", ["monday", "wednesday", "friday"], None),
                            ("Remind me every Monday and Thursday at 9 am to train", ["monday", "thursday"], "weekly"), ("Remind me on Saturday and Sunday at 10 am to call Mom and Dad", ["saturday", "sunday"], None)):
    got = tools.quick_reply(words)[1]
    assert [a.get("day") for a in got] == days and all(a["type"] == "set_reminder" and a.get("repeat") == repeat for a in got) and len({a["text"] for a in got}) == 1, (words, got)
assert got[0]["text"] == "call Mom and Dad"
got = tools.quick_reply("Remind me on Friday at 5 pm to ask about Monday and Tuesday")[1]
assert len(got) == 1 and got[0]["day"] == "friday" and "Monday and Tuesday" in got[0]["text"], got
got = tools.quick_reply("Remind me on Friday at 5 pm to ask about the plan on Monday and Tuesday")[1]
assert len(got) == 1 and got[0]["day"] == "friday" and "on Monday and Tuesday" in got[0]["text"], got
assert len(tools.quick_reply("Set an alarm for 7 am on Monday")[1]) == 1

agenda.add("Meeting", today + dt.timedelta(days=1), "15:00")
agenda.add("Meeting", today + dt.timedelta(days=2), "15:00")
action = does("Cancel tomorrow's meeting")
assert action and action["do"] == "remove", action
agenda.run(action)
assert [e["date"] for e in agenda.events()] == [(today + dt.timedelta(days=2)).isoformat()], agenda.events()
print("all the way: ok")
