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

# "add a note ..." then "delete that note" means the one just added.
reminders = tools.Reminders()
tools.run_actions(tools.quick_reply("take a note: keep me")[1], reminders)
for said in ("Delete that note.", "delete the note", "remove this note", "Delete that node."):
    tools.run_actions(tools.quick_reply("add a note: homework")[1], reminders)
    quick = tools.quick_reply(tools.fix_misheard(said))
    assert quick and quick[1] == [{"type": "note", "do": "delete_last"}], (said, quick)
    tools.run_actions(quick[1], reminders)
    left = tools.run_actions(tools.quick_reply("read my notes")[1], reminders)[0]
    assert "keep me" in " ".join(left).lower() and "homework" not in " ".join(left).lower(), (said, left)

assert tools.fix_misheard("Read my nodes.") == "Read my notes."
assert tools.fix_misheard("Add to the nodes.") == "Add to the notes."
for kept in ("send it to the nodes in the network", "what are nodes"):     # networking homework stays as it is
    assert tools.fix_misheard(kept) == kept, kept
print("All follow-up tests passed.")
