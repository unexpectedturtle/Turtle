"""Timed routines: "start study mode every day at 7 pm"."""

import time

import isolate  # noqa: F401  (throwaway data folder, no real keys or files)

import brain  # noqa: E402
import laptop  # noqa: E402
import tools  # noqa: E402

ran = []
tools.open_app = lambda name: ran.append(("app", name)) or f"Opening {name}."
laptop.set_volume = lambda value: ran.append(("volume", value)) or "ok"
laptop.set_performance_mode = lambda value: ran.append(("mode", value)) or "ok"

reminders = tools.Reminders()


def action(sentence):
    quick = tools.quick_reply(sentence)
    assert quick is not None and quick[1], sentence
    return quick[1][0]


def say(sentence):
    return " ".join(tools.run_actions([action(sentence)], reminders)[0])


# The ways of asking
for sentence in ("Start study mode every day at 7pm.", "start study mode every day at 7 p.m.",
                 "study mode daily at 19:00", "please start study mode every evening at 7",
                 "Start study mode at 7 pm every day"):
    assert action(sentence) == {"type": "routine_timer", "do": "set", "name": "study", "at": "19:00"}, sentence
assert action("start work mode every morning at 8:30")["at"] == "08:30"
assert "morning or evening" in action("start study mode every day at 7")["text"].lower()
assert action("study mode") == {"type": "routine", "name": "study"}           # "now" still works
for sentence in ("stop the timed study mode", "cancel the daily study mode", "turn off timed study mode",
                 "stop study mode every day"):
    assert action(sentence) == {"type": "routine_timer", "do": "stop", "name": "study"}, sentence

# Setting it, twice over, keeps one
assert say("start study mode every day at 6 pm").endswith("6:00 PM.")
assert say("start study mode every day at 7 pm").endswith("7:00 PM.")
assert len(reminders.items) == 1 and reminders.items[0]["routine"] == "study"
assert tools.Reminders().items == reminders.items                             # saved for after a restart

# Clearing reminders leaves it alone
reminders.add("stretch", minutes=5)
reminders.cancel("reminders", "all")
reminders.clear()
assert [r.get("routine") for r in reminders.items] == ["study"]

# On time: the routine runs, and it is set again for tomorrow
reminders.items[0]["due"] = time.time() - 5
due = reminders.pop_due()
assert len(due) == 1 and reminders.items[0]["due"] > time.time()
assert tools.run_due_routine(due[0], reminders) == "Study mode is ready."
assert ran == [("mode", "silent"), ("volume", 20), ("app", "notion")], ran

# More than half an hour late (laptop asleep): skipped today, still set for tomorrow
reminders.items[0]["due"] = time.time() - 31 * 60
assert reminders.pop_due() == [] and reminders.items[0]["due"] > time.time()

# Only your own words can time a routine, never the AI's idea
assert not brain.allowed({"type": "routine_timer", "do": "set", "name": "study", "at": "03:00"})

assert say("stop the timed study mode").startswith("Okay") and reminders.items == []
assert "isn't timed" in say("stop the timed study mode")
# The running assistant says a reminder, and runs a timed routine
import main  # noqa: E402
import voice  # noqa: E402


class Quiet:
    def __getattr__(self, name):
        return self

    def emit(self, *a):
        pass


said = []
voice.play_chime = lambda *a: None
assistant = main.Assistant.__new__(main.Assistant)
assistant.bridge, assistant.reminders, assistant.say = Quiet(), reminders, said.append
assistant.ring({"text": "stretch"})
assistant.ring({"text": "study mode", "routine": "study"})
assert said == ["Reminder: stretch", "Study mode is ready."], said
print("all timed routine checks passed")
