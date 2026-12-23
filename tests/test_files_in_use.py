"""Another program (a backup, a virus scan) holds Turtle's files: nothing gets lost, and every answer says what is true."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import ctypes
import json
import sys
import time
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import brain  # noqa: E402
import config  # noqa: E402
import diary  # noqa: E402
import memory  # noqa: E402
import store  # noqa: E402
import tools  # noqa: E402

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.restype = wintypes.HANDLE
kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
NOBODY, READERS = 0, 1                                    # who else may open the file meanwhile


def hold(path, sharing=NOBODY):
    handle = kernel.CreateFileW(str(path), 0x80000000, sharing, None, 3, 0, None)
    assert handle != wintypes.HANDLE(-1).value, (path, ctypes.get_last_error())
    return handle


reminders = tools.Reminders()
turtle = brain.Brain(reminders)
turtle.ask = lambda *args, **kwargs: {"say": "(the AI)", "actions": []}
say = lambda words: turtle.handle(words)[0]  # noqa: E731
for words in ("My name is Sam", "Remember that I like tea", "Add milk to my to-do list", "Make a note: buy a gift", "Add dentist to my calendar tomorrow at 5 pm",
              "Remind me to call Mom at 11:55 pm", "Remind me to feed the cat at 11:56 pm"):
    assert "(the AI)" not in say(words), words
files = [Path(config.DATA_DIR) / name for name in ("memory.json", "todo.json", "notes.json", "calendar.json")]
before = [path.read_bytes() for path in files]

for sharing in (NOBODY, READERS):
    handles = [hold(path, sharing) for path in files]
    for words, name in (("My name is Tom", "memory"), ("Remember that I study IT", "memory"), ("Add bread to my to-do list", "to-do list"), ("Clear my to-do list", "to-do list"),
                        ("Make a note: hello", "notes"), ("Add gym to my calendar tomorrow at 6 pm", "calendar")):
        answer = say(words)
        assert "another program" in answer.lower() and name in answer, (sharing, words, answer)
    for words, name, known in (("What's my name?", "memory", "Sam"), ("What do you remember about me?", "memory", "tea"), ("What's on my to-do list?", "to-do list", "Milk"),
                               ("Read my notes", "notes", "gift"), ("What's on my calendar tomorrow?", "calendar", "Dentist")):
        answer = say(words)
        if sharing == NOBODY:                             # "Your list is empty" would be a lie
            assert "another program" in answer.lower() and name in answer and "empty" not in answer and "no notes" not in answer and "nothing" not in answer, (words, answer)
        else:
            assert known in answer and "another program" not in answer.lower(), (words, answer)
    assert say("What time is it?") and "another program" not in say("Set the volume to 20").lower()          # what needs no file goes on
    assert [path.read_bytes() for path in files if sharing == READERS] == [kept for kept in before if sharing == READERS]
    for handle in handles:
        kernel.CloseHandle(handle)
    assert [path.read_bytes() for path in files] == before, sharing
    assert "Sam" in say("What's my name?") and "Milk" in say("What's on my to-do list?")                      # free again: all is still there

# the to-do widget on the desktop: it never shows an empty list that isn't, and what you typed stays until it is saved
from PySide6.QtWidgets import QApplication, QLabel, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])
import widgets  # noqa: E402

handle = hold(files[1])
box = widgets.TodoWidget()
shown = lambda: [w.text() for w in box.findChildren(QPushButton) + box.findChildren(QLabel) if w.parent() is not None]  # noqa: E731
assert not any("Nothing to do" in text for text in shown()), shown()
box.input.setText("Buy bread")
box.add()
assert box.input.text() == "Buy bread"
box.toggle({"text": "Milk", "done": False})                          # a click changes nothing now, and breaks nothing
kernel.CloseHandle(handle)
box.refresh()
assert any("Milk" in text for text in shown()), shown()
box.add()
assert box.input.text() == "" and any("Buy bread" in text for text in shown()), shown()
box.close()

# a reminder cancelled while its file is held stays cancelled, also after a restart
handle = hold(reminders.path, READERS)
said = say("Cancel the reminder to feed the cat")
assert "Cancelled: feed the cat" in said and [r["text"] for r in reminders.items] == ["call Mom"], said
kernel.CloseHandle(handle)
reminders.next_look = 0
reminders.pop_due()
assert [r["text"] for r in json.loads(reminders.path.read_text("utf-8"))] == ["call Mom"]
assert not reminders.unsaved

# held when Turtle starts: "you have no reminders" would not be true, and nothing new is saved over them
handle = hold(reminders.path)
late = brain.Brain(tools.Reminders())
late.ask = turtle.ask
assert "another program" in late.handle("What are my reminders?")[0].lower(), late.handle("What are my reminders?")
assert "another program" in late.handle("Cancel my reminder to call Mom")[0].lower()
late.handle("Remind me to water the plants at 11:57 pm")
kernel.CloseHandle(handle)
late.reminders.next_look = 0
late.reminders.pop_due()
assert sorted(r["text"] for r in json.loads(reminders.path.read_text("utf-8"))) == ["call Mom", "water the plants"] == sorted(r["text"] for r in late.reminders.items)
late.reminders.next_look = 0
late.reminders.pop_due()
assert len(late.reminders.items) == 2                                      # read once, not again and again

# made or cancelled while the old list is not known yet: nothing is claimed, nothing comes back, and any part of Turtle may read it first
import threading  # noqa: E402

old_time = time.time() + 86400
wake = "Wake up! It's your alarm"
json_text = json.dumps([{"text": wake, "due": old_time}, {"text": "Focus time is over", "due": old_time, "focus": 25},
                        {"text": "study mode", "due": old_time, "repeat": "daily", "clock": "08:00", "routine": "study"}])
own = config.DATA_DIR / "own.json"
own.write_text(json_text, "utf-8")
handle = hold(own)
mine = tools.Reminders(own)
mine.add(wake, at="6 am")
assert mine.cancel("alarms", "all") == tools.IN_USE == mine.clear() == mine.stop_routine("study") and len(mine.items) == 1
assert mine.time_left() != "Nothing is running."
mine.start_timer("Focus time is over", 30, focus=30)
kernel.CloseHandle(handle)
mine.next_look = 0
helper = threading.Thread(target=mine.describe)                             # another part of Turtle reads it first
helper.start(), helper.join()
assert len(mine.items) == 4 and [r["focus"] for r in mine.items if "focus" in r] == [30], mine.items
assert len(mine.read_later) == 2                                            # not made now, so not "from the phone"
assert mine.cancel("alarms", "all") == "Cancelled 2." and not mine.unsaved
assert [r["text"] for r in tools.Reminders(own).items] == [r["text"] for r in mine.items] and len(mine.items) == 2
own.write_text(json_text, "utf-8")
handle = hold(own)
mine = tools.Reminders(own)
kernel.CloseHandle(handle)
mine.next_look = 0
assert mine.clear() == "All reminders cleared." and [r["text"] for r in mine.items] == ["study mode"]

# one part of Turtle could not read a file, another part could: the first still may not save over it
import threading  # noqa: E402

handle = hold(files[3])
assert store.read_json(files[3], list) == []
kernel.CloseHandle(handle)
reader = threading.Thread(target=lambda: store.read_json(files[3], list))
reader.start(), reader.join()
try:
    store.write_json(files[3], [])
    raise SystemExit("the calendar was saved without knowing what was in it")
except PermissionError:
    pass
assert store.read_json(files[3], list)

# "forget that" while the memory is held: nothing is half forgotten, so saying it again forgets the right talk
say("Remember that I play chess")
talks = diary.count()
handle = hold(memory.FILE)
assert "another program" in say("Forget that").lower() and diary.count() >= talks
kernel.CloseHandle(handle)
assert "chess" in memory.describe()
assert "forgotten" in say("Forget that").lower() and "chess" not in memory.describe(), memory.describe()

# the settings page: your name is not gone when the file could not be changed
import settings_ui  # noqa: E402

settings_ui.installed_ollama_models = lambda: []
memory.set_name("Alex")
page = settings_ui.SettingsWindow()
page._fill()
handle = hold(memory.FILE)
page.forget()
assert page.name.text() == "Alex" and "Not everything" in page.status.text(), (page.name.text(), page.status.text())
kernel.CloseHandle(handle)
assert memory.name() == "Alex"

# "forget everything": what can be forgotten is, and it says what is left
handle = hold(memory.FILE)
said = say("Forget everything about me")
if said.endswith("?"):
    said = say("Yes")
assert "another program" in said.lower() or "in use" in said, said
assert "forgotten everything" not in said, said
assert diary.count() <= 1, diary.count()                                  # the old talks are gone, even so
kernel.CloseHandle(handle)
memory.forget_all()
assert memory.load()["facts"] == [] and memory.name() == config.USER_NAME
start = time.time()
say("What's my name?")
assert time.time() - start < 2
print("files in use: ok")
