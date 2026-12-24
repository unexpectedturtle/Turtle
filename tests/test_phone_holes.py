"""tests/test_phone_holes.py - the holes that the security check of phone control and the guard found, each tried again."""

import isolate

import threading

import agenda
import brain
import clicker
import config
import extras
import files
import media
import memory
import pc
import phone_files
import screen
import telegram_bot
import todo
import tools

brain.internet_available = lambda timeout=1.5: False
brain.Brain.ask = lambda self, prompt, system=None: {"say": "Hm.", "actions": []}
telegram_bot.change(owner=1, phone_control=True, phone_files=True)
media.play_music = lambda *a, **k: "Playing."
reminders = tools.Reminders()
bot = telegram_bot.Bot(reminders)
sent = []
bot.send = lambda token, chat, words, waits=None: sent.append(words)
bot.send_file = lambda token, chat, name, content, kind="Document": sent.append(name)


def says(words):
    import time
    sent.clear()
    bot.handle("T", {"chat": {"id": 1, "type": "private"}, "from": {"id": 1}, "date": time.time(), "text": words})
    return sent[-1]


# ---- 1. a sentence that hides "forget everything" behind another wish
wiped = []
for name in ("forget_all", "forget_talks", "forget_last", "forget_name"):
    setattr(memory, name, lambda *a, name=name, **k: wiped.append(name) or True)
for control in (True, False):
    telegram_bot.change(phone_control=control)
    for end in ("wipe our conversations", "erase your memory", "forget everything about me", "delete our chat history", "forget that", "forget my name"):
        for start in ("open youtube and play hello and", "open spotify and play hello and", "battery and", "Battery. Then", "play hello and"):
            says(f"{start} {end}")
            assert not wiped, (start, end, wiped)
telegram_bot.change(phone_control=True)

# ---- 2. deleting through a follow-up
todo.add("buy milk"), todo.add("call mom"), extras.add_note("the code of the gate"), extras.add_note("second note")
import datetime as dt
tomorrow = dt.date.today() + dt.timedelta(days=1)
agenda.add("dentist", tomorrow, "10:00")
kept = lambda: (len(todo.open_tasks()), len(extras.notes()), len(agenda.events()))
before = kept()
assert before == (2, 2, 1), before
for first, then in (("read my notes", ("delete the last one", "remove the last one", "delete it", "delete all of them", "undo that")),
                    ("read my to-do list", ("remove the first one", "delete the last one", "cancel both", "please delete the second one", "take the first one off my list")),
                    ("what's on my calendar tomorrow", ("cancel it", "delete that", "cancel all of them", "remove the first one", "okay cancel it please"))):
    for words in then:
        says(first)
        answer = says(words)
        assert kept() == before, (first, words, answer)
for made in ("add water the plants to my to-do list", "take a note: something new", "add gym to my calendar tomorrow at 5 pm"):
    says(made)
    now = kept()
    assert now != before, made
    for words in ("cancel it", "undo that", "delete it again"):
        assert "at the laptop" in says(words) and kept() == now, (made, words, sent)
    before = now
says("read my to-do list")                                             # other wishes right after a list are carried out
says("/note call that plumber")
assert extras.notes()[-1] != "something new" and "plumber" in str(extras.notes()[-1]), extras.notes()
says("set an alarm for 7 am"), says("read my to-do list")
assert len(reminders.items) == 1 and "at the laptop" not in says("cancel my alarm at 7") and not reminders.items, (reminders.items, sent)
says("set a timer for 20 minutes"), says("add feed the cat to my to-do list")
assert "at the laptop" not in says("cancel the last timer") and says("cancel my timer") and not reminders.items, (reminders.items, sent)
says("read my to-do list")
assert "Well done" in says("the first one is done")                    # finishing a task is no deleting
says("set a timer for 10 minutes")
assert len(reminders.items) == 1 and says("cancel it") and not reminders.items           # a timer may be cancelled ...
says("set a timer for 10 minutes"), says("remind me to eat in 2 hours")
for words in ("cancel all my reminders", "delete my reminders", "cancel all timers", "remove every alarm", "cancel my timers and reminders", "clear all my reminders", "cancel the reminders I set", "delete the timers and reminders"):
    says(words)
    assert len(reminders.items) == 2, words
says("what are my reminders"), says("cancel all of them")
assert len(reminders.items) == 2                                        # ... but not everything at once
telegram_bot.change(phone_control=False)
says("what are my reminders")
says("cancel the first one")
assert len(reminders.items) == 2
telegram_bot.change(phone_control=True)
at_laptop = brain.Brain(reminders)
at_laptop.handle("read my notes")
notes = len(extras.notes())
at_laptop.handle("delete the last one")
assert len(extras.notes()) == notes - 1                                 # at the laptop it still works

# ---- 4. somebody at the sign-in screen, and Turtle doesn't know voices
here = brain.Brain(tools.Reminders())
here.stranger = lambda: True
memory.add_fact("The user's name is Pim") if hasattr(memory, "add_fact") else None
for words in ("read my notes", "what's on my calendar", "what do you remember about me", "what's my name", "text Anna I'm late", "read my messages", "read my to-do list", "what are my reminders", "how long until my next reminder", "take a note: hello",
              "say that again", "read what I copied", "read my screen", "good morning", "send me a screenshot", "tell me about my day", "open spotify", "what did I miss", "let my phone get my files",
              "set a timer for 5 minutes and read my notes"):
    assert here.handle(words)[0] == brain.LOCKED, (words, here.last_said)
assert here.handle("forget everything about me")[0].startswith("I only forget") and not wiped and len(extras.notes()) == notes - 1
assert here.handle("set a timer for 5 minutes")[0] != brain.LOCKED and here.reminders.items
here.reminders.items.clear()
tools.run_actions(tools.quick_reply("set an alarm for 7 am")[1], here.reminders)
assert here.handle("turn off the alarm")[0] == brain.LOCKED and len(here.reminders.items) == 1          # tomorrow's alarm stays
here.reminders.items[0]["snoozed"] = True
assert here.handle("turn off the alarm")[0] != brain.LOCKED and not here.reminders.items                # what rang a moment ago may be stopped
assert here.handle("what time is it")[0] != brain.LOCKED and here.handle("set the volume to 20")[0] != brain.LOCKED
here.stranger = lambda: False
assert here.handle("read my notes")[0] != brain.LOCKED

# ---- 5. password files, and a window with passwords in front
opened = []
files.open_path = lambda path: opened.append(path.name) or f"Opening {path.name}."
folder = config.DATA_DIR / "Documents"
folder.mkdir(exist_ok=True)
for name in ("passwords.txt", "holiday plan.txt"):
    (folder / name).write_text("x", "utf-8")
files.search = lambda query: [p for p in folder.iterdir() if p.stem.split()[0] in query]
assert "passwords or keys" in says("open the file called passwords") and not opened
says("find the file called passwords")
files.last_found = folder / "passwords.txt"
says("open it")
assert not opened
says("open the file called holiday plan")
assert opened == ["holiday plan.txt"], opened
phone_files.whole_screen = lambda: b"png"
screen.window_in_front = lambda *a: (5, "passwords.txt - Notepad")
assert "passwords" in says("/screenshot") and "screen.png" not in sent
screen.window_in_front = lambda *a: (5, "Spotify")
says("/screenshot")
assert "screen.png" in sent

# ---- 6. no program is started by clicking in Explorer or the Start menu
pressed = []
clicker.press = lambda handle, name, files=True: pressed.append(name) or f"ok {name}"
for program, may in (("explorer", False), ("searchhost", False), ("startmenuexperiencehost", False), ("", False), ("spotify", True)):
    pressed.clear()
    pc.windows = lambda hidden=False: [(5, program, "a window")]
    says("click setup")
    assert bool(pressed) is may, program
pc.windows = lambda hidden=False: [(5, "explorer", "Downloads")]
pressed.clear()
at_laptop.handle("click setup")
assert pressed == ["setup"]                                              # with your own voice at the laptop buttons still work (files do not: test_security_round_three.py)

# ---- 7. nothing private in the log, also not the second time
written = []
telegram_bot.write_log = written.append
brain.Brain._messages = lambda self, text, action, say_now: (setattr(self, "private", True), self._remember(text, "Anna wrote: the gate code is 4711"), "Anna wrote: the gate code is 4711")[2]
assert "4711" in says("read my messages") and "4711" in says("say that again")
pc.type_text = lambda text: ""
says("type hunter2")
says("open notepad and type hunter3")
bot.hear, bot.listen = True, lambda token, voice: ("type hunter four", "")
import time
bot.handle("T", {"chat": {"id": 1, "type": "private"}, "from": {"id": 1}, "date": time.time(), "voice": {"file_id": "x"}})
assert sent[-1].startswith("I heard: type hunter four")
bot.handle("T", {"chat": {"id": 1, "type": "private"}, "from": {"id": 1}, "date": time.time() - 3600, "text": "type hunter5"})
assert not [w for w in written if "4711" in w or "hunter" in w], written
says("battery")
assert any("battery" in w.lower() for w in written)

# ---- 8. risky buttons in other languages
for word in ("slett", "kjøp nå", "löschen", "supprimer", "удалить", "satın al", "göndər", "kopen", "enviar", "ta bort"):
    assert clicker.risky(word), word
for word in ("play", "next", "silent", "home", "placeholder", "settings"):
    assert not clicker.risky(word), word

# ---- 10. "stop letting my phone control my laptop" also stops the request that is running
ran = []
real_run, tools.run_actions = tools.run_actions, lambda actions, reminders: ran.extend(actions) or ([], False, False)


def slow(self, prompt, system=None):
    telegram_bot.change(phone_control=False)
    return {"say": "Okay.", "actions": [{"type": "open_app", "name": "notepad"}]}


brain.Brain.ask = slow
assert says("something only the AI understands").startswith(brain.NOT_FROM_PHONE) and not ran
tools.run_actions = real_run

# ---- 13. Turtle's own long text is not a stranger, also in the middle of it
ticks, kernel = [50_000], pc.ctypes.windll.kernel32
real, kernel.GetTickCount = kernel.GetTickCount, lambda: ticks[0]
try:
    with pc.own_keys():
        ticks[0] += 3000
        assert pc.is_own_input(52_900) and not pc.is_own_input(49_000)
    ticks[0] += 1000
    assert pc.is_own_input(53_000) and not pc.is_own_input(53_900)
finally:
    kernel.GetTickCount = real
print("test_phone_holes ok")
