"""
clicker.py - "click Play", "like this song": press a button in the window you are using.

Windows itself says which buttons the window has (UI Automation), so Turtle presses the button with that
name and never clicks blindly. Only your own words can do this, never the AI on its own; from your phone only
after "let my phone control my laptop". Buttons that delete, send, buy or switch things off are refused.
"""

import os
import re
import subprocess
import time

RISKY = re.compile(r"delete|remove|erase|format|uninstall|reset|send|submit|post|publish|buy|purchase|pay|order|checkout|transfer|"
                   r"confirm|accept|agree|allow|approve|continue|proceed|share|donate|bid|place|unsubscribe|replace|block|grant|clear|trash|close without saving|authori[sz]e|yes|ok|shut ?down|restart|sign ?out|log ?out|discard|empty|don't save|don’t save|install|run|subscribe|book|reserve|sell|withdraw|bin|turn off|switch off|disable|exe|msi|bat|cmd|ps1|"
                   # the same in other languages, as the buttons have the language of the program
                   r"slett|slet|fjern|send inn|kjøp|køb|betal|bestill|bestil|godta|godkjenn|godkend|bekreft|bekræft|accepter|installer|ta bort|radera|skicka|köp|betala|beställ|godkänn|bekräfta|"
                   r"löschen|entfernen|senden|absenden|kaufen|bezahlen|bestellen|bestätigen|akzeptieren|zustimmen|installieren|überweisen|verwijderen|verzenden|versturen|kopen|betalen|bevestigen|"
                   r"supprimer|effacer|envoyer|acheter|payer|commander|confirmer|eliminar|borrar|enviar|comprar|pagar|confirmar|aceptar|instalar|excluir|apagar|aceitar|"
                   r"sil|gönder|göndər|satın al|öde|ödə|onayla|təsdiqlə|təsdiq et|kabul et|qəbul et|удалить|отправить|купить|оплатить|подтвердить|принять|установить", re.I)
# From the phone nothing is pressed in Explorer and the Start menu: a "button" there can be a program, or a Command Prompt.
STARTS_PROGRAMS = {"explorer", "searchhost", "searchapp", "startmenuexperiencehost", "shellexperiencehost", ""}
LIKE_NAMES = ("Add to Liked Songs", "Save to Your Library")
# The name comes in through environment variables, so nothing you say ever becomes part of the command.
SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$root = [Windows.Automation.AutomationElement]::FromHandle([IntPtr][long]$env:TURTLE_WINDOW)
$wanted = $env:TURTLE_TARGET
$kinds = if ($env:TURTLE_NO_FILES) { 'Button', 'MenuItem', 'TabItem', 'CheckBox', 'RadioButton', 'SplitButton' } else { 'Button', 'Hyperlink', 'MenuItem', 'TabItem', 'CheckBox', 'ListItem', 'RadioButton', 'SplitButton' }
$all = $root.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition)
$usable = @($all | Where-Object { $kinds -contains ($_.Current.ControlType.ProgrammaticName -replace 'ControlType.', '') -and $_.Current.IsEnabled })
$found = @($usable | Where-Object { $_.Current.Name.Trim() -eq $wanted })
# Otherwise the start of a name, whole words only, and only when a single button fits.
if (-not $found) {
    $found = @($usable | Where-Object { $_.Current.Name.Trim() -match ('^' + [regex]::Escape($wanted) + '\b') })
    if ($found.Count -gt 1) { 'none'; exit }
}
if (-not $found) { 'none'; exit }
if ($found.Count -gt 1) { 'many'; exit }
$element = $found[0]
$name = $element.Current.Name.Trim()
if ($name.Replace([string][char]0x2019, "'") -match $env:TURTLE_RISKY) { 'risky'; exit }
$pattern = $null
if ($element.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern, [ref]$pattern)) { $pattern.Invoke() }
elseif ($element.TryGetCurrentPattern([Windows.Automation.TogglePattern]::Pattern, [ref]$pattern)) { $pattern.Toggle() }
elseif ($element.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) { $pattern.Select() }
else { 'none'; exit }
"ok $name"
"""


def risky(words: str) -> bool:
    return bool(re.search(rf"\b(?:{RISKY.pattern})\b", words.replace("’", "'"), re.I))


def press(handle, name: str, files=True) -> str:
    """"ok <name>", "none", "many" or "risky". files=False: nothing in a list, because in Explorer that could start a program."""
    done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SCRIPT], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
                          env={**os.environ, "TURTLE_WINDOW": str(int(handle)), "TURTLE_TARGET": name, "TURTLE_NO_FILES": "" if files else "1",
                               "TURTLE_RISKY": rf"\b(?:{RISKY.pattern})\b"})
    lines = done.stdout.strip().splitlines()
    return lines[-1] if lines else "none"


def run(action) -> str:
    import screen
    target = " ".join(str(action.get("target") or "").split())[:60]
    like = action.get("do") == "like"
    if not like and (not target or risky(target)):
        return "I won't press that by voice. Please click it yourself."
    handle = spotify_window() if like else screen.window_in_front()[0]     # "like" is only ever done in Spotify
    if like and not handle and action.get("open"):
        handle = open_spotify()
        if not handle:
            return "I opened Spotify, but its window didn't appear. Say \"like this song\" once it has."
    if like and not handle:
        return "Spotify isn't open. Say \"open Spotify\" first."
    if not handle:
        return "I don't see an open window."
    explorer = False
    if not like:
        import pc
        program = next((program for one, program, _title in pc.windows() if one == handle), "")
        explorer = program and program in STARTS_PROGRAMS
        if action.get("phone") and program in STARTS_PROGRAMS:
            return "I don't press anything there from your phone, because it could start a program. Say: open, and the app's name."
    try:
        for name in LIKE_NAMES if like else (target,):
            said = press(handle, name, files=False) if explorer else press(handle, name)
            if said.startswith("ok"):
                return "Liked it." if like else f"I pressed {said[3:][:60]}."
            if said == "many":
                return "There are several of those buttons, so I didn't guess. Please click the one you want."
            if said == "risky":
                return "I won't press that by voice. Please click it yourself."
    except (OSError, subprocess.SubprocessError):
        return "Sorry, I couldn't reach that window."
    if like:
        return "I couldn't find the like button. Open Spotify with the song showing, and check it isn't already liked."
    if explorer:                             # Windows may hide the ".exe" of a download
        return f"I can't find a button called {target} here. I don't open files by pressing them. Say: open {target}."
    return f"I can't find a button called {target} in this window."


def open_spotify(seconds=20):
    """Start Spotify and wait for its window; the handle, or None."""
    import apps
    apps.open_app("spotify")
    for _ in range(seconds * 2):
        time.sleep(0.5)
        handle = spotify_window()
        if handle:
            time.sleep(3)                    # the window is there before its buttons are
            return handle
    return None


def spotify_window():
    """The handle of Spotify's window, or None."""
    import pc
    try:
        return next((handle for handle, program, _title in pc.windows() if program == "spotify"), None)
    except OSError:
        return None


def parse(t: str):
    t = re.sub(r"^(?:please |(?:can|could) you )+", "", t.strip(" .!?"))
    t = re.sub(r" (?:please|for me)$", "", t)
    m = re.fullmatch(r"(open spotify(?: and| then)? )?(?:like|save) (?:this|the|that) (?:song|track)(?: (?:on|in) spotify)?", t, re.I)
    if m:
        return {"type": "click", "do": "like", "target": "", **({"open": True} if m.group(1) else {})}
    # "press conference today" is a question, not a button: say "the ...", "... button", or a single word
    m = (re.fullmatch(r"(?:click|press|tap)(?: on)?(?: the)? (.{1,40}?) (?:button|link|tab)", t)
         or re.fullmatch(r"(?:click(?: on)?|press|tap(?: on)?) the (.{1,40})", t)
         or re.fullmatch(r"click(?: on)? (\S{2,40})", t) or re.fullmatch(r"(?:press|tap) (play|pause|next|previous|stop|back)()", t))
    if m and m.group(1) not in ("it", "that", "this", "here", "there", "enter", "escape", "space") and len(m.group(1).split()) <= 5:
        return {"type": "click", "do": "press", "target": m.group(1)}
    return None
