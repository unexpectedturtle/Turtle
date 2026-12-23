""""All the way up", "stop playing", "delete the reminder about Mom", "cancel tomorrow's meeting": ordinary words, done at once."""
import isolate  # noqa: F401  (first: throwaway data folder)
import datetime as dt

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
    said = r.cancel(action["kind"], action["what"]) if action and action.get("do") == "cancel" else ""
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

import memory  # noqa: E402
memory.forget_all()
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
