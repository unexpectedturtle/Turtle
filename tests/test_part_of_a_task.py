"""tests/test_part_of_a_task.py - "take milk off my list" leaves the eggs of "Buy milk and eggs"."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import brain
import todo
import tools

thinker = brain.Brain(tools.Reminders())
thinker.ask = lambda *a, **k: {"say": "AI", "actions": []}


def after(task, *said):
    todo.clear()
    todo.add(task)
    for words in said:
        thinker.handle(words)
    return todo.open_tasks()


assert after("buy milk and eggs", "take milk off my list") == ["Buy eggs"]
assert after("buy milk, eggs and bread", "take eggs off my list") == ["Buy milk and bread"]
assert after("buy milk, eggs and bread", "I bought the milk") in (["Buy eggs and bread"], ["Buy milk, eggs and bread"])
assert after("buy milk and eggs", "I finished milk") == ["Buy eggs"] and [t["text"] for t in todo.tasks() if t["done"]] == ["Buy milk"]
assert after("buy milk and eggs", "take milk and eggs off my list") == []
assert after("buy milk and eggs", "take buy milk and eggs off my list") == []
assert after("call Anna and Tom", "take Anna off my list") == []                # no shopping: one task
assert after("buy bread", "take bread off my list") == []
assert after("buy salt and pepper", "take the salt off my list") == ["Buy pepper"]
print("part of a task ok")
