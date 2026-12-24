"""
apps.py - opens any app installed on your laptop, safely.

How it stays safe:
  * Turtle can only open apps that are in your Start menu (the list Windows itself shows).
    The AI never gives Turtle a file path or a command to run - only an app NAME, which
    must match an app on that list.
  * Apps are started exactly like clicking them in the Start menu: no extra arguments,
    no scripts, no commands typed into them.
  * Admin and system tools (Command Prompt, PowerShell, Registry Editor, Quick Assist,
    remote access, uninstallers...) are blocked, so nobody - not a video, not a caller,
    not a trick on a web page - can talk Turtle into opening them.

Try it:   python apps.py discord
"""

import difflib
import json
import os
import re
import subprocess
import threading
import time

import config

# Words for apps that people say differently from their Start-menu name.
ALIASES = {
    "vs code": "visual studio code", "vscode": "visual studio code", "code": "visual studio code",
    "chrome": "google chrome", "browser": "google chrome", "edge": "microsoft edge",
    "explorer": "file explorer", "files": "file explorer", "my files": "file explorer",
    "teams": "microsoft teams", "store": "microsoft store", "to do": "microsoft to do",
    "todo": "microsoft to do", "word": "word", "telegram": "telegram desktop",
    "camera": "camera", "calculator": "calculator", "clock": "clock", "alarms": "clock",
    "chatgpt": "chatgpt classic", "minecraft": "tlauncher", "league": "league of legends",
    "cs2": "counter-strike 2", "counter strike": "counter-strike 2", "gta": "grand theft auto v enhanced",
    "gta 5": "grand theft auto v enhanced", "photos": "photos", "notes": "sticky notes",
}

# Never opened by voice. Matched against the Start-menu name (lower case, "contains").
BLOCKED = [
    "command prompt", "powershell", "terminal", "registry editor", "run", "quick assist",
    "remote desktop", "services", "local security policy", "task scheduler", "system configuration",
    "computer management", "event viewer", "recovery drive", "disk cleanup", "defragment",
    "uninstall", "component services", "odbc", "iscsi", "print management", "performance monitor",
    "resource monitor", "git bash", "git cmd", "anaconda prompt", "anaconda powershell",
    "node.js command prompt", "python 3", "node.js", "steps recorder", "control panel",
    "tor browser", "power automate", "check for updates", "install additional tools",
]

_cache = {"apps": {}, "time": 0.0}
_lock = threading.Lock()


def installed_apps(max_age=600) -> dict:
    """{start-menu name (lower case): AppID} for every app in the Start menu. Cached for 10 minutes."""
    with _lock:
        if _cache["apps"] and time.time() - _cache["time"] < max_age:
            return _cache["apps"]
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "              # or one app called "Müzik" would spoil the whole list
                 "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"],
                capture_output=True, text=True, encoding="utf-8-sig", errors="replace", timeout=20,
                creationflags=subprocess.CREATE_NO_WINDOW).stdout
            rows = json.loads(out) if out.strip() else []
            if isinstance(rows, dict):
                rows = [rows]
            apps = {}
            for row in rows:
                name, app_id = (row.get("Name") or "").strip(), (row.get("AppID") or "").strip()
                if name and app_id and not app_id.lower().startswith(("http://", "https://")):
                    apps.setdefault(name.lower(), app_id)   # skip web links that pose as apps
            if apps:
                _cache.update(apps=apps, time=time.time())
        except Exception:
            pass
        return _cache["apps"]


def is_blocked(start_name: str) -> bool:
    return _on(BLOCKED, start_name) or _yours(start_name)


def _yours(start_name) -> bool:
    """On the list in Settings? You write "Chrome" there, and Windows calls it Google Chrome."""
    for blocked in (str(b).lower().strip() for b in getattr(config, "BLOCKED_APPS", []) or []):
        if blocked and (_on([blocked], start_name) or any(re.search(rf"(?<!\w){re.escape(b)}(?!\w)", start_name.lower()) for b in {blocked, ALIASES.get(blocked, blocked)})):
            return True
    return False


def _on(names, start_name) -> bool:
    name = start_name.lower()
    return any(name == b or name.startswith(b + " ") or (len(b) > 6 and b in name) for b in (n.lower() for n in names))


def find(spoken: str):
    """'discord' -> ('discord', AppID). Returns (None, None) if there's no such app."""
    key = re.sub(r"[^\w\s.+&'-]", "", spoken.lower()).strip()
    key = re.sub(r"^(the|my) ", "", key).removesuffix(" app").removesuffix(" application").strip()
    apps = installed_apps()
    if not key or not apps:
        return None, None
    alias = ALIASES.get(key, key)
    if any(n.startswith(alias) for n in apps):       # only if you really have that one
        key = alias
    if key in apps:
        return key, apps[key]
    # "spotify" -> "spotify", "word" -> "word", "excel" -> "excel", "steam" -> "steam"
    starts = sorted((n for n in apps if n.startswith(key + " ") or n.startswith(key)), key=len)
    if starts and len(key) >= 3:
        return starts[0], apps[starts[0]]
    close = difflib.get_close_matches(key, list(apps), n=1, cutoff=0.8)
    if close:
        return close[0], apps[close[0]]
    return None, None


def has(name: str) -> bool:
    """Do you have an app with exactly this name? "google" is not Google Chrome, and "x" is not Xbox."""
    apps = installed_apps()
    return name in apps or ALIASES.get(name) in apps


def open_app(spoken: str) -> str:
    """Open an installed app by name. Returns a sentence for Turtle to say."""
    name, app_id = find(spoken)
    if not name:
        return f"Sorry, I couldn't find an app called {spoken} on this laptop."
    if _yours(name):
        return f"Sorry, {name} is on your blocked list, so I didn't open it."
    if is_blocked(name):
        return f"Sorry, I'm not allowed to open {name} - it's a system tool, so I keep it locked for safety."
    # Exactly what clicking it in the Start menu does. app_id comes from Windows' own list,
    # never from the AI, so nothing else can be run this way.
    os.startfile("shell:AppsFolder\\" + app_id)
    return f"Opening {name.title() if name.islower() else name}."


if __name__ == "__main__":
    import sys
    what = " ".join(sys.argv[1:]) or "notion"
    print(len(installed_apps()), "apps in the Start menu")
    print(what, "->", find(what), "blocked" if find(what)[0] and is_blocked(find(what)[0]) else "")
