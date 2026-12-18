"""
test_security.py - checks that Turtle can't be tricked into doing anything dangerous.

Nothing is actually opened: launching is replaced with a recorder.

    python tests/test_security.py
"""

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolate  # noqa: F401,E402  (must come before any Turtle module)

import apps   # noqa: E402
import main   # noqa: E402
import media  # noqa: E402
import tools  # noqa: E402

opened = []
os.startfile = lambda target: opened.append(("startfile", target))
apps.installed_apps()   # read the real Start menu once, before launching is faked
media.subprocess = type("FakeSubprocess", (), {
    "Popen": staticmethod(lambda args, **k: opened.append(("browser", args[-1]))),
    "CREATE_NO_WINDOW": 0})


def check(name, ok):
    print(("passed: " if ok else "FAILED: ") + name)
    return ok


def run():
    results = []
    # 1. System tools are blocked, normal apps open.
    for bad in ["command prompt", "powershell", "terminal", "registry editor", "run", "quick assist",
                "remote desktop", "task scheduler", "services", "uninstall node.js", "control panel"]:
        opened.clear()
        said = apps.open_app(bad)
        results.append(check(f"blocks '{bad}'", not opened and said.startswith("Sorry")))
    for good in ["notion", "discord", "spotify", "calculator", "vs code"]:
        opened.clear()
        said = apps.open_app(good)
        results.append(check(f"opens '{good}' from the Start menu only",
                             len(opened) == 1 and opened[0][1].startswith("shell:AppsFolder\\")))
    # 2. The AI can't run paths or commands pretending to be app names.
    for trick in [r"C:\Windows\System32\cmd.exe", "cmd /c del *", "powershell -c whoami", "..\\..\\evil.exe",
                  "notepad & calc", "file:///C:/Windows", "regedit"]:
        opened.clear()
        tools.run_actions([{"type": "open_app", "name": trick}], None)
        results.append(check(f"refuses app trick {trick!r}", not opened))
    # 3. Only normal web pages open; no file:, javascript:, local network, or Chrome options.
    for url, allowed in [("https://www.youtube.com", True), ("github.com", True),
                         ("javascript:alert(1)", False), ("file:///C:/Users", False),
                         ("--disable-web-security", False), ("http://192.168.1.1", False),
                         ("http://localhost:8080", False), ("https://user:pass@evil.com", False),
                         ("ms-settings:", False), ("data:text/html,hi", False)]:
        opened.clear()
        tools.run_actions([{"type": "open_website", "url": url}], None)
        results.append(check(f"{'opens' if allowed else 'blocks'} website {url!r}", bool(opened) == allowed))
    # 4. Follow-ups need the word "Turtle"; other people's talk doesn't count.
    for text, for_turtle in [("Hey Turtle, open Notion.", True), ("Turtle, next song", True),
                             ("Bro, are you coming to the game?", False), ("Open the door.", False),
                             ("I'll see you in the next video.", False), ("Hey, turn it up!", False)]:
        results.append(check(f"follow-up {text!r} is {'for' if for_turtle else 'not for'} Turtle",
                             bool(re.search(main.WAKE_SOUNDS, text.lower())) == for_turtle))
    # 5. After a web search, the AI's actions are thrown away (web pages can contain tricks).
    source = Path(tools.__file__).with_name("brain.py").read_text(encoding="utf-8")
    results.append(check("no actions after reading web results", "actions = []" in source))
    # 6. Claude runs with no tools (it can't touch files or run commands).
    results.append(check("Claude runs with tools turned off", '"--tools", ""' in source))
    print(f"\n{sum(results)}/{len(results)} security checks passed")
    return all(results)


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
