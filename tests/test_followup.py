"""Answering Turtle's questions, and "delete my notes" (from real talk in the log)."""
import time

import isolate  # noqa: F401  (throwaway data folder)
import brain
import tools

HINT = "You just asked the user"


def prompt_after(turtle_said, answer="Unexpected turtle."):
    b = brain.Brain(tools.Reminders())
    b.history, b.last_talk = [("Open my profile on GitHub.", turtle_said)], time.time()
    return b._build_prompt(answer)


assert HINT in prompt_after("I don't know your username. Tell me your username and I'll open your profile.")
assert HINT in prompt_after("What is your GitHub username?")
assert HINT in prompt_after("Which city? I can add the weather.")
assert HINT not in prompt_after("Opening Notion.")
for offer in ("Opening Spotify. Anything else?", "Opening Spotify. What can I do next?",
              "Unexpected, but I'll take it. Is there something I can help you with?"):
    assert HINT not in prompt_after(offer), offer
assert HINT not in brain.Brain(tools.Reminders())._build_prompt("hello")

# "delete my notes" doesn't say which: ask, never guess and delete.
for said in ("Delete my notes.", "Delete my nodes.", "clear the notes"):
    say, actions = tools.quick_reply(tools.fix_misheard(said))
    assert actions[0]["type"] == "answer" and "delete all my notes" in actions[0]["text"], (said, actions)

assert tools.fix_misheard("Read my nodes.") == "Read my notes."
assert tools.fix_misheard("Add to the nodes.") == "Add to the notes."
for kept in ("send it to the nodes in the network", "what are nodes"):     # networking homework stays as it is
    assert tools.fix_misheard(kept) == kept, kept
print("All follow-up tests passed.")
