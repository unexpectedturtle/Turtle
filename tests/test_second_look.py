"""Faults a second look found: the shopping list, louder and brighter by steps, codes in messages, "text mom please"."""
import isolate  # noqa: F401  (first: throwaway data folder)
import brain
import config
import messages
import todo
import tools


def does(words):
    quick = tools.quick_reply(words)
    return quick[1] if quick else None


# the shopping list is part of the to-do list: clearing it leaves everything else alone
for text in ("Do my homework", "Buy milk", "Buy eggs", "Get a haircut", "Call Bob"):
    todo.add(text)
for words in ("Remove everything from my shopping list", "Clear my shopping list", "Delete all the things on the shopping list"):
    assert does(words) == [{"type": "todo", "do": "clear_shopping"}], (words, does(words))
assert not brain.from_phone({"type": "todo", "do": "clear_shopping"}) and not brain.allowed({"type": "todo", "do": "clear_shopping"})
said = todo.run({"do": "clear_shopping"})
assert "milk" in said and "eggs" in said and todo.open_tasks() == ["Do my homework", "Get a haircut", "Call Bob"], said
assert "Buy milk" in (config.DATA_DIR / "todo_deleted.json").read_text("utf-8")               # a copy, in case it was said by mistake
todo.run({"do": "clear"})
assert "Buy milk" in (config.DATA_DIR / "todo_deleted.json").read_text("utf-8")               # a second clearing doesn't push it out
for words in ("Delete everything from the list", "Delete everything on the list"):
    assert does(words) == [{"type": "todo", "do": "clear"}], (words, does(words))
assert "nothing" in todo.run({"do": "clear_shopping"}).lower()
assert not any(a.get("do") == "clear" for a in does("Open Notion and delete everything in the list") or [])
assert does("Delete everything on my to-do list") == [{"type": "todo", "do": "clear"}]

# louder, quieter, brighter and darker by so much
for words, do, value in (("Now turn the volume up by 20", "volume_change", 20), ("Okay turn the volume down by 15", "volume_change", -15), ("Raise the volume level by 10", "volume_change", 10),
                         ("Turn the volume up 20 percent", "volume_change", 20), ("Turn the volume down 10", "volume_change", -10), ("Turn the volume up to 80", "volume", 80), ("Turn the volume up 80", "volume", 80),
                         ("Now set the volume to 30", "volume", 30), ("Set the volume level to 45", "volume", 45), ("Lower the volume to 20", "volume", 20),
                         ("Turn the brightness up by 20", "brightness_change", 20), ("Turn the brightness down by thirty", "brightness_change", -30), ("Turn the brightness up one level", "brightness_change", 20),
                         ("Turn the brightness down one notch", "brightness_change", -20), ("Turn the brightness up to 70", "brightness", 70), ("Set the brightness level to 50", "brightness", 50), ("Brightness 40", "brightness", 40)):
    got = does(words)
    assert got and (got[0]["do"], got[0]["value"]) == (do, value), (words, got)

# codes and passwords stay silent, also in lines like these
for text, who in (("482913. Valid for 5 minutes.", "Verification Codes"), ("The wifi password is blue7horse9cat", "Anna"), ("My password is sunshine", "Anna"), ("The wifi password\u2019s sunshine", "Anna"), ("The password for the wifi at home is sunshine", "Anna"), ("Anna: 4821", "Family")):
    assert "sent a code" in messages._aloud({"who": who, "app": "WhatsApp", "text": text}), text
for text in ("Can you log in at 10am?", "I forgot my password again", "Can you log in on the 15th?", "Log in for 30min", "See you at 5", "The code review went well"):
    assert "sent a code" not in messages._aloud({"who": "Anna", "app": "WhatsApp", "text": text}), text
assert messages.parse("Read the messages from my friends")["who"] == "" and messages.parse("Read the messages from my family")["who"] == "family"

# a message with only "please" in it is no message
for words in ("Text mom please", "Message Bob now", "Text mom for me", "Text Anna again", "Text mom now please", "Text mom back please", "Text mom for me please"):
    assert not does(words), (words, does(words))
assert does("Text Anna: I'm late")[0]["say"] == "I'm late" and does("Text Anna please call me")[0]["say"] == "please call me"
assert tools.fix_misheard("It was me on Discord") == "It was me on Discord"

# the AI's idea "mute" is exact too, and doesn't switch the sound on again
import laptop
import media
laptop.mute, muted = lambda on=True: muted.append(on) or "Muted.", []
media.media_key = lambda *a, **k: muted.append("key")
assert tools.run_actions([{"type": "media", "key": "mute"}], tools.Reminders())[0] == ["Muted."] and muted == [True]
print("second look: ok")

# one verb for two things, and two numbers in one sentence
for words, wanted in (("Volume 30 and brightness 40", [("volume", 30), ("brightness", 40)]), ("Set volume and brightness to 50", [("volume", 50), ("brightness", 50)]),
                      ("Set the volume to 20 and the brightness to 70", [("volume", 20), ("brightness", 70)]), ("Turn the volume and the brightness down by 10", [("volume_change", -10), ("brightness_change", -10)])):
    assert [(a["do"], a["value"]) for a in does(words) or []] == wanted, (words, does(words))
for words in ("Turn up the volume and brightness", "Turn up the volume and brightness please", "Turn up the volume and the brightness a bit", "Turn the brightness and the volume up"):
    got = does(words)
    assert len(got) == 2 and {"type": "media", "key": "volume_up"} in got and {"type": "laptop", "do": "brightness_change", "value": 20} in got, (words, got)
for words, value in (("Max volume", 100), ("Full volume please", 100), ("Half volume", 50), ("Minimum volume", tools.WORD_NUMBERS["minimum"])):
    assert does(words) == [{"type": "laptop", "do": "volume", "value": value}], (words, does(words))
for words in ("Play the previous song", "Previous", "Previous song", "Play the last track", "Go back to the previous song"):
    assert does(words) == [{"type": "media", "key": "previous"}], (words, does(words))
for words, key in (("Turn the volume up one notch", "volume_up"), ("Turn the volume down a notch", "volume_down"), ("Volume up two levels", "volume_up")):
    assert does(words) == [{"type": "media", "key": key}], (words, does(words))
assert does("Play Last Christmas")[0]["type"] == "play_music"

# a fact keeps the capital letters you would write
import memory
tools.quick_reply("Remember that I study IT at Oxford and my friend is Anna")
assert memory.load()["facts"][-1] == "You study IT at Oxford and your friend is Anna", memory.load()["facts"]
print("two things at once: ok")

# a command after "play ..." is a command, and a song title with "and" stays whole
for words, song, second in (("Play some jazz and louder", "some jazz", "media"), ("Play some jazz and turbo mode", "some jazz", "laptop"), ("Play some jazz and volume 30", "some jazz", "laptop"), ("Play Hello by Adele and max volume", "hello by adele", "laptop"),
                            ("Play some jazz and I have a meeting tomorrow at 3 pm", "some jazz", "calendar"), ("Play lofi on YouTube and flip a coin", "lofi", "fun"), ("Play some jazz and unmute", "some jazz", "laptop")):
    got = does(words)
    assert len(got) == 2 and got[0]["query"].lower() == song and got[1]["type"] == second, (words, got)
for title in ("Rock and Roll", "Hide and Seek", "Give and Take", "Stop and Stare", "Rise and Shine", "Search and Destroy", "Wait and Bleed", "Cigarettes and Alcohol", "Black and Yellow", "Beauty and the Beast", "Us and Them", "Salt and Light",
              "Smoke and Mirrors", "Lost and Found", "Time and Time Again", "Ebony and Ivory", "Up and Down", "Fire and Lights Out", "Love and Battery", "Day and Night", "Come and Get It", "Shake and Bake", "Me and My Broken Heart"):
    got = does(f"Play {title}")
    assert got and len(got) == 1 and got[0]["query"].lower() == title.lower(), (title, got)
print("play and then: ok")
