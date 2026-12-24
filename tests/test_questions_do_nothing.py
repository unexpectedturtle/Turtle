"""tests/test_questions_do_nothing.py - "How do I open the settings and cancel all my alarms?" is a question: nothing is done."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import itertools

import tools

ASKS = ("how do I", "how can I", "tell me how to", "what happens if I", "why should I", "do you know how to", "should I", "when should I", "what is the best way to", "is it safe to", "will it help to")
ORDERS = ("lock my laptop", "cancel all my alarms", "delete my notes", "open Chrome", "take a screenshot", "clear my to-do list", "set an alarm for 7", "text Mom hello", "mute the laptop", "close Spotify",
          "empty the trash", "shut down the laptop", "go to sleep", "turn off the password alerts", "stop guarding my laptop", "let my phone control my laptop", "remind me to eat at 5", "play some jazz")


def done(words):
    found = tools.quick_reply(words)
    return {a["type"] for a in found[1]} - tools._ONLY_TELLS if found else set()


wrong = [f"{ask} {order}" for ask, order in itertools.product(ASKS, ORDERS) if done(f"{ask} {order}?")]
wrong += [f"{ask} {first}{glue}{order}" for ask, first, glue, order in itertools.product(ASKS, ("open the settings", "check my RAM usage"), (" and ", ", then "), ORDERS) if done(f"{ask} {first}{glue}{order}?")]
assert not wrong, (len(wrong), wrong[:6])

# a story is no order either
for front, order in itertools.product(("I was going to", "I was just about to", "I almost", "imagine I", "I hate when you", "I forgot to"), ORDERS):
    assert not done(f"{front} open the settings and {order}") and not done(f"{front} {order}"), (front, order)

# and what is an order stays one
for words, kinds in (("what time is it and set an alarm for 7", {"set_reminder"}), ("can you open Chrome and lock my laptop", {"open_app", "laptop"}), ("open the settings and mute the laptop", {"open_app", "laptop"}),
                     ("how much battery do I have and open Chrome", {"laptop", "open_app"}), ("play how do I live and set a timer for 5 minutes", {"play_music", "set_reminder"}),
                     ("lock my laptop", None), ("take a screenshot", None), ("cancel all my alarms", None), ("remind me to ask how to open Chrome at 5", {"set_reminder"})):
    assert done(words) == kinds if kinds else done(words), (words, done(words))
print("questions do nothing: ok")
