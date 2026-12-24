"""
messages.py - "do I have new messages?", "read my WhatsApp messages", "what did Anna write to me?".

WhatsApp and similar apps have no free, official way to read personal chats. What Turtle can read is what
Windows itself keeps in its notification list: new messages that you have not opened or cleared yet.

It is OFF until you switch it on in Settings. Turtle looks only when you ask, and only at the apps below.
The messages are read aloud on this laptop. They never go to Claude, the log or the diary, and to your phone only
if you say "send that to my phone", or if your phone may control the laptop and you ask from there. Nothing in them can make Turtle do anything. It can't answer or delete a message.
"""

import json
import os
import re
import subprocess
import time

import config

APPS = {"whatsapp": "WhatsApp", "telegram": "Telegram", "discord": "Discord", "messenger": "Messenger", "signal": "Signal", "instagram": "Instagram",
        "teams": "Teams", "slack": "Slack", "viber": "Viber", "phone link": "Phone Link", "snapchat": "Snapchat"}
OFF = "Reading messages is switched off. You can allow it in my settings: \"Read my new messages aloud when I ask\"."
MOST = 5                  # messages read in one go
LONGEST = 300             # letters of one message
# Windows' own list, through the PowerShell that is always there. Only the wanted apps' texts leave this script.
READER = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.UI.Notifications.Management.UserNotificationListener, Windows.UI.Notifications.Management, ContentType = WindowsRuntime]
$null = [Windows.UI.Notifications.UserNotification, Windows.UI.Notifications, ContentType = WindowsRuntime]
$asTask = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$listener = [Windows.UI.Notifications.Management.UserNotificationListener]::Current
if ($listener.GetAccessStatus() -ne 'Allowed') { 'refused'; exit }
$kind = [Collections.Generic.IReadOnlyList[Windows.UI.Notifications.UserNotification]]
$task = $asTask.MakeGenericMethod($kind).Invoke($null, @($listener.GetNotificationsAsync([Windows.UI.Notifications.NotificationKinds]::Toast)))
$null = $task.Wait(10000)
foreach ($one in $task.Result) {
    try { $app = $one.AppInfo.DisplayInfo.DisplayName } catch { continue }
    if ($app -notmatch $env:TURTLE_APPS) { continue }
    $words = $one.Notification.Visual.GetBinding([Windows.UI.Notifications.KnownNotificationBindings]::ToastGeneric)
    if ($null -eq $words) { continue }
    @{ app = "$app"; at = $one.CreationTime.ToUnixTimeSeconds(); lines = @($words.GetTextElements() | ForEach-Object { "$($_.Text)" }) } | ConvertTo-Json -Compress
}
'done'
"""


def waiting(app="") -> tuple:
    """([{app, who, text, at}], problem), the newest first."""
    wanted = [app] if app in APPS else list(APPS)
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", READER], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=25, env={**os.environ, "TURTLE_APPS": rf"\b({'|'.join(wanted)})\b"}, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return [], "Windows didn't show me your notifications. Try again."
    lines = [line for line in done.stdout.split("\n") if line.strip()]
    if lines and lines[0].strip() == "refused":
        return [], "Windows doesn't let me see your notifications. You can allow it in Windows Settings, under Privacy, Notifications."
    if not lines or lines[-1].strip() != "done":
        return [], "Windows didn't show me your notifications. Try again."
    found = []
    for line in lines[:-1]:
        try:
            one = json.loads(line)
            texts = [" ".join(str(part).split()) for part in one["lines"]]
            name = next((nice for key, nice in APPS.items() if key in one["app"].lower()), None)
            if name and texts and texts[0]:
                found.append({"app": name, "who": texts[0][:60], "text": " ".join(texts[1:])[:LONGEST * 4], "at": float(one["at"])})
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return sorted(found, key=lambda one: -one["at"]), ""


_APP = rf"(?:{'|'.join(APPS)})"
_ANY = rf"(?:(?:my|any|the|all|all my|some) )?(?:(?:new|unread|latest|last|newest|recent) )?(?:(?P<app>{_APP}) )?(?:messages?|texts|dms|chats)"
_FROM = rf"(?: from (?P<who>(?!my (?:phone|telegram|laptop)\b)[\w .'-]{{1,30}}?))?(?: (?:on|in) (?P<app2>{_APP}))?"
_START = r"(?:(?:hey|please|okay|ok|so|and|now) )*(?:(?:can|could|would|will) you )?(?:please )?"
_READ = re.compile(rf"{_START}(?:read|check|tell me|show me)(?: me)?(?: out)? {_ANY}{_FROM}(?: aloud| out loud| to me| for me| please)*")
_CHECK = re.compile(rf"{_START}(?:check|read)(?: my| the)? (?P<app>{_APP})")
_COUNT = re.compile(rf"(?:do i have|have i got|did i get|are there|is there|i have|got)? ?{_ANY}{_FROM}(?: for me| today| yet| waiting)*")
_NEWS = re.compile(rf"(?:what(?:'s| is) new|anything new|is there anything new)(?: on| in) (?:my )?(?P<app>{_APP})")
_WHO = re.compile(rf"(?:did (?:anyone|anybody|someone|somebody)|has (?:anyone|anybody)|who(?: has| just)?) (?:text|texted|write|wrote|written|message|messaged)(?: to)? me(?: (?:on|in) (?P<app>{_APP}))?(?: today| yet)?")
_WHAT = re.compile(rf"what did (?P<who>[\w .'-]{{1,30}}?) (?:write|text|message|send)(?: to)? me(?: (?:on|in) (?P<app>{_APP}))?|did (?P<who2>[\w .'-]{{1,30}}?) (?:write|text|message)(?: to)? me(?: (?:on|in) (?P<app2>{_APP}))?")


def parse(text: str):
    t = re.sub(r"\s+", " ", re.sub(r"[?!,]|\.(?!\w)", " ", text.lower().replace("\u2019", "'").replace("whats app", "whatsapp"))).strip()
    t = re.sub(r"(?: (?:please|for me|to me|aloud|out loud))+$", "", t) if not re.match(r"(?:what|who|did|has)\b", t) else t         # "what did Anna write to me"
    if re.search(r"\b(?:error|warning|this message|that message)\b", t) or len(t) > 120:
        return None
    for pattern, do in ((_WHO, "count"), (_WHAT, "read"), (_READ, "read"), (_CHECK, "read"), (_NEWS, "read"), (_COUNT, "count")):
        m = pattern.fullmatch(t)
        if not m:
            continue
        parts = m.groupdict()
        app, who = parts.get("app") or parts.get("app2") or "", (parts.get("who") or parts.get("who2") or "").strip()
        if pattern is _COUNT and not re.match(r"(?:do i|have i|did i|are there|is there|any|(?:my )?(?:new|unread))\b", t):
            return None                                  # only "messages": too little to go on
        if pattern is _READ and not (app or who) and re.fullmatch(r".*\b(?:read|check|me)(?: out)? (?:the |my |any )?message", t):
            return None                                  # "read my message": the one on the screen
        if pattern is _CHECK and app in ("signal", "teams", "messenger", "slack") and f"my {app}" not in t:
            return None                                  # "check the signal"
        who = re.sub(r"^(?:my|the) ", "", who)           # "my mom" is saved as "Mom"
        if who in ("friends", "everyone", "everybody", "anyone", "anybody", "people"):
            who = ""
        if re.fullmatch(r"(?:the |my )?(?:you|i|we|he|she|it|they|turtle|claude)", who):
            return None
        last = {"last": True} if re.search(r"\b(?:last|latest|newest) (?:\w+ )?message\b", t) else {}
        return {"type": "messages", "do": do, "app": app, "who": who, **last}
    return None


_CODE = re.compile(r"\w*code\w*|\b(?:otp|pins?|2fa|kod\w*|verif\w*|password\w*|parol\w*|şifr\w*|пароль\w*|код\w*)\b|\b(?:log|sign) ?in\b", re.I)
_SECRET = re.compile(r"\b(?=\w*\d)(?!\d{1,3}(?:[ap]m|st|nd|rd|th|min|mins|sec|km|kg|gb|mb|eur|usd)\b)[A-Za-z0-9]{4,}\b|\d[\d -]{2,}\d")            # 482913, 123-456, F4K2P
_PASSWORD_IS = re.compile(r"\b(?:password|passcode|parol\w*|şifr\w*|пароль)\b(?:['\u2019]s\b|[^.?!]{0,60}(?:\bis\b|:))", re.I)


def keeps_a_code(text: str, who="") -> bool:
    return bool(_CODE.search(f"{who} {text}") and _SECRET.search(text) or _PASSWORD_IS.search(text)
                or re.fullmatch(r"(?:[^\d:]{1,30}:)?\W*\d[\d -]{2,8}\d\W*", text))                # in a group: "Anna: 4821"


def _aloud(one: dict) -> str:
    import clip
    who = f"{one['who']} on {one['app']}"
    if keeps_a_code(one["text"], one["who"]):
        return f"{who} sent a code. I don't read codes aloud."
    if clip.other_letters(one["text"]):
        return f"{who} wrote in letters I can't read aloud."
    text = clip.for_reading(one["text"][:LONGEST]) if one["text"] else ""
    return f"{who}: {text}" if text.strip(" .") else f"{who} sent something without words."


def answer(do="read", app="", who="", last=False) -> tuple:
    """(what to say, whether there are words of other people in it)."""
    if not config.READ_MESSAGES:
        return OFF, False
    found, problem = waiting(app)
    if problem:
        return problem, False
    if who:
        found = [one for one in found if re.search(rf"\b{re.escape(who)}\b", one["who"], re.I)]
    where = (f" from {who.title()}" if who else "") + (f" on {APPS[app]}" if app in APPS else "")
    if not found:
        return f"I see no new messages{where}. I only see the ones you haven't opened yet.", False
    if last:
        return _aloud(found[0]), True
    number = f"{len(found)} new message{'s' if len(found) > 1 else ''}"
    if do == "count":
        people = list(dict.fromkeys(f"{one['who']} on {one['app']}" for one in found))
        more = f", and {len(people) - MOST} more" if len(people) > MOST else ""
        return f"You have {number}, from {', '.join(people[:MOST])}{more}. Say \"read my messages\" to hear {'them' if len(found) > 1 else 'it'}.", True
    said = [_aloud(one) for one in found[:MOST]]
    if len(found) > MOST:
        said.append(f"And {len(found) - MOST} older.")
    return f"You have {number}. " + " ".join(said), True


if __name__ == "__main__":
    started = time.time()
    seen, trouble = waiting()
    print(trouble or f"{len(seen)} messages are waiting ({time.time() - started:.1f} s)")       # never what is in them
