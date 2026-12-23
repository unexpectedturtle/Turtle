"""Faults a second look found: the shopping list, louder and brighter by steps, codes in messages, "text mom please"."""
import isolate  # noqa: F401  (first: throwaway data folder)
import brain
import messages
import todo
import tools


def does(words):
    quick = tools.quick_reply(words)
    return quick[1] if quick else None


# the shopping list is part of the to-do list: clearing it leaves everything else alone
for text in ("Do my homework", "Buy milk", "Buy eggs", "Call Bob"):
    todo.add(text)
for words in ("Remove everything from my shopping list", "Clear my shopping list", "Delete all the things on the shopping list"):
    assert does(words) == [{"type": "todo", "do": "clear_shopping"}], (words, does(words))
assert not brain.from_phone({"type": "todo", "do": "clear_shopping"}) and not brain.allowed({"type": "todo", "do": "clear_shopping"})
assert "2" in todo.run({"do": "clear_shopping"}) and todo.open_tasks() == ["Do my homework", "Call Bob"]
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
for text, who in (("482913. Valid for 5 minutes.", "Verification Codes"), ("The wifi password is blue7horse9cat", "Anna"), ("My password is sunshine", "Anna"), ("Anna: 4821", "Family")):
    assert "sent a code" in messages._aloud({"who": who, "app": "WhatsApp", "text": text}), text
for text in ("Can you log in at 10am?", "I forgot my password again", "See you at 5", "The code review went well"):
    assert "sent a code" not in messages._aloud({"who": "Anna", "app": "WhatsApp", "text": text}), text
assert messages.parse("Read the messages from my friends")["who"] == "" and messages.parse("Read the messages from my family")["who"] == "family"

# a message with only "please" in it is no message
for words in ("Text mom please", "Message Bob now", "Text mom for me", "Text Anna again"):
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
