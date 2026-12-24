"""A reminder, an alarm or a timer without a time: Turtle asks when, and your next sentence is the answer. No AI is needed for it.
And what the small offline AI makes up by itself (a time, "every day", another job) is not done."""
import datetime as dt
import json
import logging
import types

import isolate  # noqa: F401  (throwaway data folder)
import brain
import config
import followup
import tools


def talk(*said, remote=False, control=False, reply=None, source="claude"):
    """(the answers, what is set, how often the AI was asked)"""
    reminders, asked = tools.Reminders(config.DATA_DIR / "when.json"), []
    reminders.items = []
    b = brain.Brain(reminders)
    b.remote, b.control = remote, control
    replies = list(reply) if isinstance(reply, list) else [reply or {"say": "Hm.", "actions": []}]

    def ask(prompt, *a, **k):
        asked.append(prompt)
        b.last_source = source
        return brain.parse_reply(json.dumps(replies[min(len(asked), len(replies)) - 1]))
    b.ask = ask
    answers = [b.handle(s)[0] for s in said]
    return answers, [(r["text"], round(r["due"] / 20), r.get("repeat")) for r in reminders.items], len(asked)


def near(one, two):
    return len(one) == len(two) and all(a[0] == b[0] and abs(a[1] - b[1]) <= 1 and a[2] == b[2] for a, b in zip(one, two))


# ------------------------------------------------------------------ the short talk gives what the whole sentence gives
for first, answer, whole in (
        ("Remind me to call Mom", "At five.", "Remind me at five to call Mom"), ("Remind me to call Mom", "5 pm", "Remind me at 5 pm to call Mom"),
        ("Remind me to call Mom", "In 10 minutes", "Remind me in 10 minutes to call Mom"), ("Remind me to call Mom", "ten minutes", "Remind me in 10 minutes to call Mom"),
        ("Remind me to call Mom", "half an hour", "Remind me in half an hour to call Mom"), ("Remind me to call Mom.", "Tomorrow at 8", "Remind me tomorrow at 8 to call Mom"),
        ("Remind me to call Mom", "On Friday at 3 pm", "Remind me on Friday at 3 pm to call Mom"), ("Remind me to call Mom", "Friday at 3 pm", "Remind me on Friday at 3 pm to call Mom"),
        ("Remind me to call Mom", "Half past seven", "Remind me at half past seven to call Mom"), ("Remind me to call Mom", "Um, let's say noon", "Remind me at noon to call Mom"),
        ("Remind me to call Mom", "Every day at 8 am", "Remind me every day at 8 am to call Mom"), ("Can you remind me to call Mom?", "Five", "Remind me at five to call Mom"),
        ("Please remind me to call Mom", "at 8 am tomorrow", "Remind me at 8 am tomorrow to call Mom"), ("Remind me about the meeting", "at 5", "Remind me at 5 about the meeting"),
        ("Remind me on Friday to call Mom", "at 5", "Remind me on Friday at 5 to call Mom"), ("Remind me tomorrow to call Mom", "nine", "Remind me tomorrow at nine to call Mom"),
        ("Remind me to call Mom tomorrow", "at 9 am", "Remind me to call Mom tomorrow at 9 am"), ("Remind me to call Mom tomorrow", "tomorrow at 9 am", "Remind me tomorrow at 9 am to call Mom"),
        ("Remind me every day to drink water", "at 8 am", "Remind me every day at 8 am to drink water"), ("Remind me to buy milk and bread", "at 6 pm", "Remind me at 6 pm to buy milk and bread"),
        ("Remind me to buy 2 apples", "at 6 pm", "Remind me at 6 pm to buy 2 apples"), ("Remind me tomorrow", "at 9 am", "Remind me tomorrow at 9 am"),
        ("Set an alarm", "7", "Set an alarm for 7"), ("Set an alarm", "for 7 am tomorrow", "Set an alarm for 7 am tomorrow"), ("Set an alarm, please", "Seven thirty", "Set an alarm for seven thirty"),
        ("Set an alarm for Friday", "at 7", "Set an alarm for Friday at 7"), ("Set an alarm for tomorrow", "six", "Set an alarm for tomorrow at six"),
        ("Wake me up tomorrow", "8", "Wake me up tomorrow at 8"), ("Wake me up", "at 8", "Wake me up at 8"), ("Wake me up tomorrow morning", "at 8", "Wake me up tomorrow morning at 8"),
        ("Set a timer", "10 minutes", "Set a timer for 10 minutes"), ("Set a timer", "Ten.", "Set a timer for ten minutes"), ("Start a timer please", "for half an hour", "Set a timer for half an hour"),
        ("I need an alarm", "7 am", "Set an alarm for 7 am")):
    for remote, control in ((False, False), (True, False), (True, True)):
        answers, now, ai = talk(first, answer, remote=remote, control=control)
        expected, right, _ = talk(whole, remote=remote, control=control)
        assert right and near(now, right) and not ai, (first, answer, remote, answers, now, right, ai)
        assert answers[0].endswith("?") and (answers[1] == expected[0] or "minute" in answers[1]), (first, answers, expected)

# the question fits what is missing
for first, question in (("Remind me to call Mom", "When should I remind you?"), ("Remind me on Friday to call Mom", "At what time?"), ("Set an alarm", "For what time?"),
                        ("Wake me up tomorrow", "At what time?"), ("Set a timer", "For how long?")):
    assert talk(first)[0] == [question] and not talk(first)[1], (first, talk(first))

# first only the day, then the time
for said, whole in ((("Remind me to call Mom", "Tomorrow", "at 9 am"), "Remind me tomorrow at 9 am to call Mom"), (("Set an alarm", "on Friday", "7"), "Set an alarm for Friday at 7"),
                    (("Wake me up", "tomorrow morning", "8"), "Wake me up tomorrow morning at 8"), (("Remind me to call Mom", "in two days", "at 5"), "Remind me in two days at 5 to call Mom")):
    answers, now, ai = talk(*said)
    assert answers[1] == "At what time?" and near(now, talk(whole)[1]) and not ai, (said, answers, now)

# afterwards it can be changed, as always
assert near(talk("Remind me to call Mom", "at 5 pm", "make it 6 pm")[1], talk("Remind me at 6 pm to call Mom")[1])

# ------------------------------------------------------------------ no answer: nothing is set, and the sentence goes its normal way
for reply in ("Never mind", "No.", "forget it"):
    answers, now, ai = talk("Remind me to call Mom", reply)
    assert not now and not ai and answers[1] == "Okay, I changed nothing.", (reply, answers)
for reply in ("What time is it?", "Volume 30", "What's 5 plus 5?", "Set a timer for 10 minutes", "Set an alarm for 7 am", "Tell him I'm late at 5"):
    answers, now, ai = talk("Remind me to call Mom", reply)
    assert not any("Mom" in text for text, _, _ in now), (reply, answers, now)
# ... also after "Set an alarm", where the text of the alarm is always the same: only a time is an answer
for first in ("Set an alarm", "Wake me up tomorrow", "Set a timer", "Remind me to call Mom", "Remind me tomorrow"):
    for reply in ("Volume 20", "Text Anna I'm coming at 8", "Remind me at 5 to call Bob", "Brightness 40", "Play Hello at volume 5", "Note 5 eggs", "I have 2 cats"):
        answers, now, ai = talk(first, reply)
        _, right, _ = talk(reply)
        assert near(now, right), (first, reply, answers, now, right)
assert not talk("Remind me to call Mom", "What time is it?", "at five")[1]                      # only the very next sentence

# what is no such wish, or says when in another way, still goes to the AI
for said in ("Remind me what I said", "Remind me who that was", "Remind me to call Mom when I get home", "Remind me to call Mom later", "Remind me to call Mom after lunch", "Remind me of something nice",
             "Remind me about it", "Remind me about that", "Remind me to do that",
             "What do you remind me to do", "Did you remind me to call Mom", "Don't remind me to call Mom", "He said remind me to call Mom", "Remind me next month to call Mom", "I hate it when you wake me up"):
    answers, now, ai = talk(said)
    assert ai == 1 and not now and answers == ["Hm."], (said, answers, now, ai)


# ------------------------------------------------------------------ the offline AI makes things up
def offline(text, say, *actions, source="ollama"):
    return talk(text, reply={"say": say, "actions": list(actions)}, source=source)


HOME = "Remind me to call Mom when I get home"
answers, now, _ = offline(HOME, "Okay.", {"type": "set_reminder", "text": "call Mom", "at": "18:42", "day": "tomorrow"})
assert not now and answers == ["When should I remind you? Tell me the time."], (answers, now)
assert len(offline(HOME, "Okay.", {"type": "set_reminder", "text": "call Mom", "at": "18:42", "day": "tomorrow"}, source="claude")[1]) == 1          # Claude knows more: it asks by itself
# ... but a time that you did say counts, also in the sentence before
assert len(offline("See to it that I'm up by 8 tomorrow", "Okay.", {"type": "set_reminder", "text": "Get up", "at": "08:00", "day": "tomorrow"})[1]) == 1
EXAM = {"say": "Okay.", "actions": [{"type": "set_reminder", "text": "exam", "at": "08:00", "day": "tomorrow"}]}
for first, answer, then, many in (("My exam starts tomorrow, isn't that early?", "Good luck!", "I want a reminder about it", 0), ("My exam starts tomorrow", "Shall I remind you at 8?", "Yes, that would be great", 1),
                                  ("My exam starts tomorrow", "When should I remind you?", "Let's take eight", 1), ("My exam starts tomorrow", "It is 6:42 PM.", "I want a reminder about it", 0),
                                  ("It was 30 degrees outside", "Nice.", "I want a reminder about it when I get home", 0), ("My exam starts tomorrow", "Good luck!", "I want a reminder to buy 2 tickets when I get home", 0),
                                  ("My exam starts tomorrow", "Good luck!", "One of my friends wants that I get a reminder", 0)):
    assert len(talk(first, then, reply=[{"say": answer, "actions": []}, EXAM], source="ollama")[1]) == many, (first, answer, then)
# "every day" only when you said so
now = offline("See to it that I'm up by 8 tomorrow", "Okay.", {"type": "set_reminder", "text": "Get up", "at": "08:00", "repeat": "daily"})[1]
assert near(now, [(text, due, None) for text, due, _ in talk("Remind me tomorrow at 8 am to Get up")[1]]), now
assert offline("See to it that I'm up by 8 every morning", "Okay.", {"type": "set_reminder", "text": "Get up", "at": "08:00", "repeat": "daily"})[1][0][2] == "daily"

# ... also when it writes "every day" where the day belongs
now = offline("See to it that I'm up by 8 tomorrow", "Okay.", {"type": "set_reminder", "text": "Get up", "at": "08:00", "day": "daily"})[1]
assert len(now) == 1 and now[0][2] is None, now
# the day of something else is not the day of the reminder
day = lambda hour: (dt.datetime.now().replace(hour=hour, minute=0, second=0, microsecond=0) + dt.timedelta(days=dt.datetime.now().hour >= hour)).timestamp()
now = offline("My exam is tomorrow, so I want to be reminded at 8 tonight", "Okay.", {"type": "set_reminder", "text": "exam", "at": "20:00"})[1]
assert near(now, [("exam", round(day(20) / 20), None)]), now

CANT = "I can't do that one yet."
did = []
tools.run_actions, real_run = (lambda actions, *a, **k: did.append([x["type"] for x in actions]) or real_run([], *a, **k)), tools.run_actions
for said, say, action in (("Switch to the next window", "Switching to the next window.", {"type": "media", "key": "next"}), ("Press enter", "Okay.", {"type": "media", "key": "play_pause_off"}),
                          ("Call Mom", "Calling Mom.", {"type": "file", "do": "find", "query": "mom"}), ("Take a photo of my cat", "I'll take a photo of your cat.", {"type": "laptop", "do": "screenshot"})):
    did.clear()
    answers = offline(said, say, action)[0]
    assert answers == [CANT] and did in ([], [[]]), (said, answers, did)
    did.clear()
    offline(said, say, action, source="claude")
    assert did == [[action["type"]]], (said, did)
for said, action in (("I wonder which files I have about Mom", {"type": "file", "do": "find", "query": "mom"}), ("I don't like this one, give me the next song already", {"type": "media", "key": "next"}), ("It's too loud in here for me, honestly", {"type": "media", "key": "volume_down"}),
                     ("I'd love a picture of my screen right about now", {"type": "laptop", "do": "screenshot"})):
    did.clear()
    offline(said, "Okay.", action)
    assert did == [[action["type"]]], (said, did)
tools.run_actions = real_run
# it promises something and does nothing
for said, say in (("Call Mom", "I'll call Mom for you. Let me know the exact day and time."), ("Rename this file to report", "I'll rename the file to 'report'."), ("Install Chrome", "Sure, I'll install Chrome now."),
                  ("Rename this file to report", "Renaming the file to 'report' now."), ("Print this page", "Printing this page.")):
    assert offline(said, say)[0] == [CANT], (said, offline(said, say)[0])
# a job it may not do on its own idea: it isn't done, so it doesn't say so either
assert offline("Rename this file to report", "Renaming the file to 'report'.", {"type": "file", "do": "rename", "query": "report"})[0] == [CANT]
assert offline("Take the dentist out of everything", "I've removed your appointment.", {"type": "calendar", "do": "remove", "text": "dentist"})[0][0].startswith("I haven't changed anything yet.")
# an answer to a question is no empty promise, and a question back must be heard
for said, say in (("How do I fix slow Wi-Fi?", "Restarting the router usually helps."), ("I hate my slow Wi-Fi", "Restarting the router usually helps."), ("Plan my week", "Sure, I'll set a reminder. What time?"),
                  ("What do I do with old photos?", "Deleting the ones you never look at.")):
    assert offline(said, say)[0] == [say], (said, offline(said, say)[0])
for say in ("I'll be here if you need me.", "I can't call anyone. You'll have to do that yourself.", "Paris is the capital of France."):
    assert offline("Tell me something about it", say)[0] == [say], say
# "Let me check." and then nothing: it must answer from what it knows. The sentence itself never goes to a search engine
searched = []
tools.web_search = lambda query, *a, **k: searched.append(query) or "Mount Everest is 8,849 metres tall."
answers, _, ai = talk("How tall is Mount Everest", reply=[{"say": "Let me check.", "actions": []}, {"say": "It is 8,849 metres tall.", "actions": []}], source="ollama")
assert answers == ["It is 8,849 metres tall."] and not searched and ai == 2, (answers, searched, ai)
answers, _, ai = talk("How tall is Mount Everest", reply={"say": "Let me check.", "actions": []}, source="ollama")
assert answers == ["Sorry, I don't know that."] and ai == 2 and not searched, (answers, ai)
# without the web it is told to use what it knows
prompts = []
for result, told in (("(Search failed: no internet)", True), ("(No results found.)", True), ("- Everest: 8,849 metres", False)):
    tools.web_search = lambda query, *a, **k: result
    one = brain.Brain(tools.Reminders(config.DATA_DIR / "when.json"))
    prompts.clear()
    one.ask = lambda prompt, *a, **k: prompts.append(prompt) or brain.parse_reply(json.dumps({"say": "It is 8,849 metres tall.", "actions": [] if len(prompts) > 1 else [{"type": "web_search", "query": "everest"}]}))
    assert one.handle("How tall is Mount Everest")[0] == "It is 8,849 metres tall." and len(prompts) == 2
    assert ("what you know yourself" in prompts[1]) == told and (result in prompts[1]) == (not told), prompts[1][-300:]
tools.web_search = lambda query, *a, **k: searched.append(query) or "Nothing."
searched.clear()
assert offline("Does Anna still take her medicine", "Let me check.")[0] == ["Sorry, I don't know that."] and not searched
# what it does search for is not in the log, where you may not expect it
lines, catcher = [], logging.Handler()
catcher.emit = lambda record: lines.append(record.getMessage())
logging.getLogger("turtle").addHandler(catcher)
logging.getLogger("turtle").setLevel(logging.INFO)
offline("Something about medicine", "Let me check.", {"type": "web_search", "query": "medicine of Anna"})
assert searched and not any("Anna" in line for line in lines) and any("earching the web" in line for line in lines), (searched, lines)

# ------------------------------------------------------------------ the AI can't put a wish into your mouth, also not on the phone
TRICK = {"type": "reminders", "do": "when", "kind": "reminder", "start": "remind me", "what": "to call mom", "own": "to call mom. Take a photo with my camera", "text": "remind me to call mom", "bare": "remind me to call mom", "day": False}
photos = []
tools.UI_HOOKS["telegram"] = lambda *a, **k: photos.append(a) or "Sent."
for trick in (TRICK, {k: v for k, v in TRICK.items() if k != "kind"}, {"type": "reminders", "do": "when"}):
    for remote, control in ((False, False), (True, False), (True, True)):
        answers, now, _ = talk("Tell me something", "at 5", remote=remote, control=control, reply={"say": "When?", "actions": [trick]})
        assert not now and not photos and len(answers) == 2, (trick, remote, control, answers, now, photos)
del tools.UI_HOOKS["telegram"]

# ------------------------------------------------------------------ midnight between the question and the answer: "tomorrow" would be another day
real = followup.dt
reminders = tools.Reminders(config.DATA_DIR / "when.json")
reminders.items = []
one = brain.Brain(reminders)
assert one.handle("Remind me tomorrow to call Mom")[0] == "At what time?"
followup.dt = types.SimpleNamespace(date=types.SimpleNamespace(today=lambda: real.date.today() + real.timedelta(days=1)), datetime=real.datetime, timedelta=real.timedelta)
assert "new day" in one.handle("at 9")[0] and not reminders.items, reminders.items
followup.dt = real

print("when: ok")
