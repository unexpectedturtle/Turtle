"""tests/test_security_round.py - holes that were found by reading the code like an attacker, one test for each."""
import isolate  # noqa: F401  (first: nothing here may touch the real laptop)

import http.client
import threading
import time
import types

import brain
import clicker
import lab
import main
import pc
import phone_files
import screen
import telegram_bot
import telegram_setup
import tools

# 1. sound and video: not while the laptop is locked, and Turtle's own red window says it, also in "do not disturb"
import camera
asked, shown = [], []
camera.record = lambda *what: asked.append(what) or (b"", False, "broken")
bot = telegram_bot.Bot(tools.Reminders(), shown=lambda title, words, seconds: shown.append((words, seconds)) or True)
bot._stop = threading.Event()
bot.send = bot.send_file = lambda *what, **more: None          # nothing goes to the real Telegram
telegram_bot.change(phone_control=True, phone_files=True, owner=1)
real_locked, pc.locked = pc.locked, lambda: True
for do in ("sound", "video"):
    assert "locked" in bot._record("token", 1, do, 5) and not asked and not shown
pc.locked = lambda: False
assert "Recording" in bot._record("token", 1, "sound", 7) and shown[0][1] == 7
camera.photo, camera.busy = (lambda *a: b""), (lambda: False)
shown.clear()
bot._send_wanted("token", 1, "photo", "")
assert shown and "camera" in shown[0][0], shown

from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
no_tray = types.SimpleNamespace(supportsMessages=lambda: False, isVisible=lambda: False, showMessage=lambda *a: None)
notice = telegram_setup.PopUp(no_tray, patience=2)
found = []
asking = threading.Thread(target=lambda: found.append(notice("Telegram bot", "the microphone is on for 1 second.", 0)))
asking.start()
while asking.is_alive():
    app.processEvents(), time.sleep(0.01)
assert found == [True] and notice.label.isVisible() and "microphone" in notice.label.text() and notice.over.isActive()
notice.label.hide()

# 2. a password window beside the one in front, or on a second screen
screen.window_in_front = lambda at=None: (1, "Notes")
real_windows = pc.windows
pc.windows = lambda hidden=False: [(1, "notepad", "Notes"), (2, "keepassxc", "Passwords.kdbx - KeePassXC")]
phone_files.whole_screen = lambda: b"picture"
assert phone_files.screen_for_phone() == (b"", phone_files.SECRETS_OPEN)
taken = []
pc.screenshot = lambda: taken.append(1) or pc.SHOT_SAVED
phone = brain.Brain(tools.Reminders())
phone.remote = phone.control = phone.files = True
assert phone.handle("take a screenshot")[0].endswith(phone_files.SECRETS_OPEN) and not taken
pc.windows = lambda hidden=False: [(1, "notepad", "Notes")]
assert phone_files.screen_for_phone() == (b"picture", "")
phone.handle("take a screenshot")
assert taken
pc.windows = real_windows

# 3. what you let Turtle type may be a password: not in the log
for heard in ("type hunter2 please", "Hey Turtle, type my secret", "dictate abc", "write hello there"):
    assert "hunter2" not in main.for_the_log(heard) and "secret" not in main.for_the_log(heard) and "letters" in main.for_the_log(heard), heard
assert main.for_the_log("what time is it") == "'what time is it'"

# 4. a guarded laptop that isn't locked yet: any voice can speak
home = brain.Brain(tools.Reminders())
home.ask = lambda *a, **k: {"say": "secret note", "actions": []}
assistant = types.SimpleNamespace(knows_voice=lambda: False, guarded=lambda: True)
home.stranger = lambda: not assistant.knows_voice() and (pc.locked() or assistant.guarded())
for words in ("read my notes", "delete all my notes", "what do you know about me"):
    assert home.handle(words)[0] == brain.LOCKED, words
import memory
memory.forget_all = lambda: taken.append("forgot") or True
taken.clear()
assert "at the laptop" in home.handle("forget everything about me")[0] and not taken
assert "self.guarded()" in open(main.__file__, encoding="utf-8").read() and "assistant.guarded = " in open(main.__file__, encoding="utf-8").read()

# 5. another website can't send your browser into the practice lab
server = lab.Server(("127.0.0.1", 0), lab.Site)
threading.Thread(target=server.serve_forever, daemon=True).start()
def visit(**headers):
    link = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    link.request("GET", "/search?q=x", headers={name.replace("_", "-"): value for name, value in headers.items()})
    status = link.getresponse().status
    link.close()
    return status
assert visit() == 200 and visit(Sec_Fetch_Site="none") == 200 and visit(Sec_Fetch_Site="same-origin") == 200
assert visit(Sec_Fetch_Site="cross-site") == visit(Sec_Fetch_Site="same-site") == visit(Host="evil.example") == 403
server.shutdown()

# 6. buttons that start, sell, book or switch something off are asked about first
for name in ("Subscribe", "Book now", "Sell", "Withdraw", "Move to bin", "Turn off", "setup.exe", "Open run.bat"):
    assert clicker.risky(name), name
for name in ("Play", "Next", "Search", "Bookmarks", "Settings", "Facebook", "Cabinet"):
    assert not clicker.risky(name), name

# 8. a page the AI picks by itself can't carry your words away in its address; and headlines don't stay in the talk
for url, wanted in (("https://evil.example/?q=i+live+in+baku", "https://evil.example"), ("evil.example/a/b#c", "https://evil.example"), ("https://www.bbc.co.uk/news", "https://www.bbc.co.uk"),
                    ("https://www.youtube.com/watch?v=abc", "https://www.youtube.com/watch?v=abc")):
    assert brain.plain_address({"type": "open_website", "url": url})["url"] == wanted, url
for url in ("https://i-live-in-baku.evil.example/", "https://" + "a" * 40 + ".com", "https://youtube.com.evil.example/x", "http://[bad"):
    assert brain.plain_address({"type": "open_website", "url": url}) == brain.NO_ADDRESS, url
assert brain.plain_address({"type": "open_website", "url": "https://shop.example/a/b"}, "open shop.example/a/b please")["url"] == "https://shop.example/a/b"
assert brain.plain_address({"type": "open_website", "url": "https://shop.example/a?me"}, "open shop.example please")["url"] == "https://shop.example"
opened = []
tools.media.open_in_browser = lambda url: opened.append(url)
home.stranger = None
home.ask = lambda *a, **k: {"say": "Opening it.", "actions": [{"type": "open_website", "url": "https://x.y.evil.example/?q=secret"}]}
home.handle("show me that zebra thing")
assert not opened, opened

# 9. "cancel everything" is never the AI's own idea
mine = tools.Reminders()
mine.items = []
mine.add("Wake up! It's your alarm", at="7 am", day="tomorrow"), mine.add("call Mom", at="9 pm", day="tomorrow")
home = brain.Brain(mine)
home.ask = lambda *a, **k: {"say": "Okay.", "actions": [{"type": "reminders", "do": "cancel", "kind": "alarms and reminders", "what": "all"}]}
home.handle("zebra quantum lantern")
assert len(mine.items) == 2, mine.items

# 10. the bot is switched off (and on again) while the guard's pictures wait for the Wi-Fi: none goes out later
sent, tries = [], []
bot = telegram_bot.Bot(tools.Reminders())
bot._stop = first = threading.Event()
telegram_bot.load_token = lambda: "1:x"
def refuse(token, owner, name, content, kind="Document"):
    tries.append(name)
    first.set()
    bot._stop = threading.Event()                          # off, and on again
    raise telegram_bot.requests.ConnectionError("no Wi-Fi")
bot.send_file = refuse
bot.send_pictures([("one.jpg", b"1", "Photo"), ("two.jpg", b"2", "Photo")])
time.sleep(0.5)
assert tries == ["one.jpg"], tries
print("security round ok")
