"""Three wishes in one sentence: all of them are done, or the brain gets the whole sentence. Nothing is dropped silently."""
import isolate  # noqa: F401  (first: throwaway data folder)
import random

import tools


def low(action):
    return str(action).lower().replace(" ", "")


def does(words, remote=False):
    quick = tools.quick_reply(words, remote=remote)
    return quick and quick[1]


for words, kinds in (("Set a timer for 5 minutes, brightness 40 and volume 30", ["set_reminder", "laptop", "laptop"]), ("Brightness 40, turbo mode and open YouTube", ["laptop", "laptop", "open_website"]),
                     ("Set an alarm for 7 am, then turbo mode, then volume 30", ["set_reminder", "laptop", "laptop"]), ("Please close Spotify and set an alarm for 7 am, and turbo mode, thanks", ["close_app", "set_reminder", "laptop"]),
                     ("Add milk to my list, brightness 40 and set an alarm for 7 am", ["todo", "laptop", "set_reminder"]), ("I have a meeting tomorrow at 3 pm and next song and turbo mode", ["calendar", "media", "laptop"])):
    got = does(words)
    assert got is None or [a["type"] for a in got] == kinds, (words, got)
assert does("Set a timer for 5 minutes, brightness 40 and volume 30")[1]["value"] == 40
assert does("I have a meeting tomorrow at 3 pm please")[0]["text"] == "meeting"

# your own words stay whole, commas and all
assert does("Take a note: buy cable, call Bob, and lock the door")[0]["text"] == "buy cable, call Bob, and lock the door"
assert does("Add eggs, milk and bread to my shopping list")[0]["text"] == "Buy eggs, milk and bread"
assert len(does("Remind me at 5 to eat, drink and take a break")) == 1 and len(does("Text Anna I'm late, sorry, volume 30 is too loud")) == 1

for words, text in (("Remind me tomorrow at 9 am to call Bob, thanks", "call Bob"), ("Remind me at 5 pm to buy milk, eggs and Bob's cake, thank you", "buy milk, eggs and Bob's cake"), ("Remind me at 5 pm to say thanks", "say thanks"),
                    ("Remind me at 5 pm to thank Anna", "thank Anna")):
    got = does(words)
    assert got[0]["text"] == text, (words, got)
got = does("Open Spotify, play some jazz and silent mode")
assert [a["type"] for a in got] == ["play_music", "laptop"] and got[0]["query"] == "some jazz", got
assert does("Open YouTube and play Rock and Roll")[0] == {"type": "play_music", "query": "rock and roll", "app": "youtube"}

ALL = ("Open YouTube|Pause the music|Volume 30|Mute|Brightness 40|Turbo mode|Lock my laptop|Set a timer for 5 minutes|Set an alarm for 7 am|How much battery do I have|Add milk to my list|What's on my list|"
       "I have a meeting tomorrow at 3 pm|Tell me a joke|What is 7 times 8|Start a pomodoro|Close Spotify|Next song").split("|")
alone = {a: does(a) for a in ALL}
rng, lost, asked = random.Random(5), [], 0
for _ in range(500):
    three = rng.sample(ALL, 3)
    a, b, c = (w if w.startswith("I ") else w[0].lower() + w[1:] for w in three)
    words = rng.choice((f"{three[0]}, {b} and {c}", f"{three[0]} and {b} and {c}", f"{three[0]}, then {b}, then {c}", f"Please {a} and {b}, and {c}, thanks", f"Hey Turtle, {a}, {b} and {c} please", f"{three[0]}. {three[1]}. {three[2]}."))
    got = does(words)
    asked += got is None
    if got is not None and sorted(low(x) for w in three for x in alone[w]) != sorted(map(low, got)):
        lost.append((words, got))
assert not lost, (len(lost), lost[:3])
print(f"three wishes: ok ({asked} of 500 go to the AI)")
