"""
pcsec.py - is this laptop, and your own home network, safe? Turtle only LOOKS; it never changes anything.

  "is my laptop safe?"                  firewall, antivirus, updates, programs that start with Windows
  "check my laptop for vulnerabilities" installed programs, open ports, possible known weaknesses
  "check the wi-fi networks near me"    names, signal and protection (it never connects or guesses passwords)
  "what devices are on my network?"     asks first, and only on a network Windows calls private

Full reports are kept in data/reports on this laptop.
"""

import datetime as dt
import json
import re
import socket
import subprocess
import threading
import winreg

import webcheck

# Installed programs whose known weaknesses can be looked up: (pattern in the name, product).
PROGRAMS = ((r"^7-zip", "7-Zip"), (r"^vlc media player", "VLC"), (r"^python 3\.\d+\.\d+", "Python"),
            (r"^git$|^git version", "Git"), (r"^notepad\+\+", "Notepad++"), (r"^winrar", "WinRAR"),
            (r"^putty", "PuTTY"), (r"^node\.js", "Node.js"))
webcheck.CPE.update({"7-zip": "7-zip:7-zip", "vlc": "videolan:vlc_media_player", "python": "python:python",
                     "git": "git-scm:git", "notepad++": "notepad-plus-plus:notepad\\+\\+", "winrar": "rarlab:winrar",
                     "putty": "putty:putty", "node.js": "nodejs:node.js"})


def parse(t: str):
    """What was asked for, as an action. Anything else -> None."""
    t = re.sub(r"\bwi[ -]?fi\b", "wifi", t.lower()).strip(" .!?")
    laptop = r"(?:laptop|computer|pc)"
    ask = r"(?:(?:can|could) you )?(?:please )?"
    if re.fullmatch(rf"{ask}(?:is my {laptop} (?:safe|secure|protected)|check (?:my|the) {laptop}(?:'s)? security|"
                    rf"(?:do a |run a )?security check (?:of|on) my {laptop}|how safe is my {laptop})", t):
        what = "safe"
    elif re.fullmatch(rf"{ask}(?:check|scan) (?:my|the|this) {laptop} for (?:vulnerabilities|weaknesses)|"
                      rf"{ask}(?:run a |do a )?vulnerability (?:check|scan)(?: of| on)?(?: my| this)?(?: {laptop})?", t):
        what = "vulnerabilities"
    elif re.fullmatch(rf"{ask}(?:check|scan|show(?: me)?|list)(?: the)? wifi(?: networks?)?(?: near me| around(?: me)?| nearby)?|"
                      rf"what wifi networks are (?:there|near me|around(?: me)?|nearby)", t):
        what = "wifi"
    elif re.fullmatch(rf"{ask}(?:(?:what|which) devices are (?:on|connected to) my (?:network|wifi)|who(?: is|'s) on my (?:network|wifi)|"
                      rf"(?:check|scan|show(?: me)?|list)(?: the)? devices on my (?:network|wifi))", t):
        what = "devices"
    else:
        return None
    return {"type": "pccheck", "what": what}


# ------------------------------------------------------------------ asking Windows
def _run(args, timeout=60, encoding="utf-8") -> str:
    return subprocess.run(args, capture_output=True, text=True, encoding=encoding, errors="replace", timeout=timeout,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout


def _powershell(script: str):
    """Run a read-only PowerShell command and give back its answer as data (None if it failed)."""
    out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'; "
                f"ConvertTo-Json -Depth 4 -Compress -InputObject ({script})"])
    try:
        return json.loads(out)
    except ValueError:
        return None


def _list(value) -> list:
    return value if isinstance(value, list) else [] if value is None else [value]


# ------------------------------------------------------------------ is my laptop safe?
def safety_facts() -> dict:
    return _powershell(
        "@{firewall=@(Get-NetFirewallProfile | ForEach-Object {@{name=$_.Name; on=[string]$_.Enabled}}); "
        "antivirus=@(Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct | "
        "ForEach-Object {@{name=$_.displayName; state=$_.productState}}); "
        "updated=[string](Get-HotFix | Sort-Object InstalledOn -Descending | Select-Object -First 1 | "
        "ForEach-Object {$_.InstalledOn.ToString('yyyy-MM-dd')}); "
        "startup=@(Get-CimInstance Win32_StartupCommand | ForEach-Object {$_.Name})}") or {}


def safety(facts: dict):
    """(what to say, the full text, the facts)."""
    problems, lines = [], ["FIREWALL"]
    firewall = _list(facts.get("firewall"))
    for profile in firewall:
        lines.append(f"  {profile['name']}: {'on' if profile['on'] == 'True' else 'OFF'}")
    off = [p["name"] for p in firewall if p["on"] != "True"]
    if off:
        problems.append(f"The firewall is off for {', '.join(off)} networks.")
    if not firewall:
        problems.append("I couldn't read the firewall.")
    lines += ["", "ANTIVIRUS"]
    working = False
    for product in _list(facts.get("antivirus")):
        state = int(product.get("state") or 0)
        on, current = (state >> 12) & 0xF == 1, state & 0xFF == 0
        working = working or (on and current)
        lines.append(f"  {product['name']}: {'on' if on else 'off'}{'' if current else ', out of date'}")
    if facts.get("antivirus") is None:
        problems.append("I couldn't read the antivirus.")
    elif not working:
        problems.append("I found no antivirus that is on and up to date.")
    lines += ["", "UPDATES"]
    try:
        days = (dt.date.today() - dt.date.fromisoformat(facts.get("updated") or "")).days
        lines.append(f"  Last Windows update installed {facts['updated']} ({days} days ago)")
        if days > 45:
            problems.append(f"Windows was last updated {days} days ago.")
    except ValueError:
        lines.append("  I couldn't read when Windows was last updated")
        problems.append("I couldn't read when Windows was last updated.")
    startup = _list(facts.get("startup"))
    lines += ["", "STARTS WITH WINDOWS"] + [f"  - {name}" for name in startup]
    say = " ".join(problems) if problems else "The firewall and antivirus are on, and updates are recent."
    if facts.get("startup") is not None:
        say += f" {len(startup)} program{' starts' if len(startup) == 1 else 's start'} with Windows."
    return say, "\n".join(["PROBLEMS"] + ([f"  - {p}" for p in problems] or ["  none found"]) + [""] + lines), \
        {**facts, "problems": problems}


# ------------------------------------------------------------------ vulnerabilities
def installed_programs() -> list:
    found = {}
    places = ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
              (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
              (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"))
    for root, path in places:
        try:
            folder = winreg.OpenKey(root, path)
        except OSError:
            continue
        for index in range(winreg.QueryInfoKey(folder)[0]):
            try:
                key = winreg.OpenKey(folder, winreg.EnumKey(folder, index))
                name = str(winreg.QueryValueEx(key, "DisplayName")[0])
            except OSError:
                continue
            try:
                version = str(winreg.QueryValueEx(key, "DisplayVersion")[0])
            except OSError:
                version = ""
            found[name] = version
    return sorted(found.items(), key=lambda item: item[0].lower())


def known_products(programs) -> list:
    """The installed programs that can be looked up, with the version the database understands."""
    wanted = {}
    for name, version in programs:
        for pattern, product in PROGRAMS:
            if re.search(pattern, name, re.I):
                # "Python 3.13.7 (64-bit)" says it better than its installer's number 3.13.7150.0.
                m = re.search(r"\d+(?:\.\d+)+", name) if product == "Python" else re.match(r"\d+(?:\.\d+){0,2}", version)
                if m:                              # two installed: look up the older one
                    number = lambda v: tuple(int(x) for x in v.split("."))
                    wanted[product] = min(m.group(0), wanted.get(product, m.group(0)), key=number)
    return [{"product": product, "version": version} for product, version in wanted.items()]


def open_ports():
    """[(port, program)], or None if Windows gave no answer."""
    rows = _powershell(
        "@(Get-NetTCPConnection -State Listen | Where-Object {$_.LocalAddress -ne '127.0.0.1' -and $_.LocalAddress -ne '::1'} | "
        "ForEach-Object {@{port=$_.LocalPort; program=[string](Get-Process -Id $_.OwningProcess).ProcessName}})")
    return None if rows is None else sorted({(row["port"], row["program"]) for row in _list(rows)})


def vulnerabilities(programs, ports, found, updated=""):
    try:
        days = (dt.date.today() - dt.date.fromisoformat(updated or "")).days
        update = f"The last Windows update was installed {days} days ago."
    except ValueError:
        update = "I couldn't read when Windows was last updated."
    lines = ["UPDATES", f"  {update}", "  (This doesn't search for waiting updates: check Windows Update for that.)", "",
             "OPEN PORTS (programs waiting for connections from the network)"]
    lines += [f"  {port}: {program or 'unknown'}" for port, program in ports or []] or ["  none found" if ports is not None else "  I couldn't read them"]
    lines += ["", "POSSIBLE WEAKNESSES (candidates only: a version number alone proves nothing)"]
    for c in found:
        lines.append(f"  {c['product']} {c['version']}: " + (c.get("error") or f"{c['total']} listed"))
        lines += [f"    {w['id']} (score {w['score']}): {w['about']}" for w in c.get("worst", [])]
    left = [p for p in known_products(programs) if p["product"] not in {c["product"] for c in found}] if found else []
    lines += [f"  {p['product']} {p['version']}: not looked up this time" for p in left]
    if not found:
        lines.append("  none of the programs I can look up are installed")
    lines += ["", "This product uses data from the NVD API but is not endorsed or certified by the NVD.", "",
              f"INSTALLED PROGRAMS ({len(programs)})"] + [f"  {name}  {version}" for name, version in programs]
    listed = [c for c in found if c.get("total")]
    failed = [c for c in found if c.get("error") and "doesn't know" not in c["error"]]
    unknown = [c for c in found if c.get("error") and c not in failed]
    say = f"{update} " + ("I couldn't read the open ports. " if ports is None else f"{len(ports)} port{' is' if len(ports) == 1 else 's are'} open to the network. ")
    say += (f"{', '.join(c['product'] for c in listed[:3])} {'has' if len(listed) == 1 else 'have'} listed weaknesses to check, "
            "so update them." if listed else
            "I couldn't reach the weakness database." if failed and len(failed) == len(found) else "I found no listed weaknesses in the programs I looked up.")
    if failed and len(failed) < len(found):
        say += f" The database didn't answer about {', '.join(c['product'] for c in failed)}."
    if unknown:
        say += f" It doesn't know your version of {', '.join(c['product'] for c in unknown)}."
    if left:
        say += f" {len(left)} program{'s were' if len(left) != 1 else ' was'} not looked up this time."
    return say, "\n".join(lines), {"updated": updated, "ports": ports, "candidates": found, "programs": programs}


# ------------------------------------------------------------------ wi-fi networks near me
def parse_wifi(out: str) -> list:
    networks = []
    for line in out.splitlines():
        key, _, value = (part.strip() for part in line.partition(":"))
        if re.fullmatch(r"SSID \d+", key):
            networks.append({"name": value or "(hidden)", "protection": "", "signal": 0})
        elif networks and key == "Authentication":
            networks[-1]["protection"] = value
        elif networks and key == "Signal":
            networks[-1]["signal"] = max(networks[-1]["signal"], int(re.sub(r"\D", "", value) or 0))
    return sorted(networks, key=lambda n: -n["signal"])


def weak(protection: str) -> str:
    if protection.lower().startswith("open"):
        return "open: anyone nearby can read what is sent"
    if "wep" in protection.lower():
        return "WEP: broken long ago"
    if re.match(r"wpa-", protection.lower()):
        return "old WPA"
    return ""


def wifi(out: str):
    networks = parse_wifi(out)
    if not networks:
        why = ("Windows needs Location turned on to list Wi-Fi networks. It's in Settings, under Privacy and security."
               if re.search(r"location", out, re.I) else "I couldn't see any Wi-Fi networks. Is Wi-Fi turned on?")
        return why, why, {"networks": []}
    lines = [f"{'SIGNAL':8}{'PROTECTION':22}NAME"]
    lines += [f"{str(n['signal']) + '%':8}{n['protection']:22}{n['name']}" + (f"   <-- {weak(n['protection'])}" if weak(n["protection"]) else "")
              for n in networks]
    bad = [n for n in networks if weak(n["protection"])]
    unread = [n for n in networks if not n["protection"]]             # Windows in another language names this line differently
    say = f"I see {len(networks)} Wi-Fi network{'' if len(networks) == 1 else 's'}. "
    say += (f"{len(bad)} {'is' if len(bad) == 1 else 'are'} open or old, so don't use {'it' if len(bad) == 1 else 'them'}."
            if bad else "" if unread else "All of them are protected.")
    if unread:
        say = f"{say.strip()} I couldn't read how {'they are' if len(unread) == len(networks) else f'{len(unread)} of them are'} protected, so I can't say if they are safe."
    return say, "\n".join(lines), {"networks": networks}


# ------------------------------------------------------------------ devices on my network
def network_is_private() -> bool:
    rows = _list(_powershell("@(Get-NetConnectionProfile | ForEach-Object {[string]$_.NetworkCategory})"))
    return bool(rows) and all(row == "Private" for row in rows)


def neighbours() -> list:
    """Devices this laptop has recently heard from. Nothing is sent out to find more."""
    rows = _list(_powershell("@(Get-NetNeighbor -AddressFamily IPv4 | Where-Object {$_.State -ne 'Unreachable'} | "
                             "ForEach-Object {@{ip=$_.IPAddress; mac=$_.LinkLayerAddress}})"))
    found = {}
    for row in rows:
        ip, mac = row.get("ip") or "", (row.get("mac") or "").upper()
        first = int(ip.split(".")[0]) if ip[:1].isdigit() else 0
        if not mac or mac in ("00-00-00-00-00-00", "FF-FF-FF-FF-FF-FF") or first >= 224 or ip.endswith(".255"):
            continue
        found[ip] = {"ip": ip, "mac": mac, "name": ""}

    def name(device):
        try:
            device["name"] = socket.gethostbyaddr(device["ip"])[0]
        except OSError:
            pass
    asking = [threading.Thread(target=name, args=(d,), daemon=True) for d in found.values()]
    for thread in asking:
        thread.start()
    for thread in asking:
        thread.join(3)
    return sorted(found.values(), key=lambda d: tuple(int(x) for x in d["ip"].split(".")))


def devices(found: list):
    lines = ["Devices this laptop has recently heard from (quiet ones may be missing)", ""]
    lines += [f"  {d['ip']:16}{d['mac']:20}{d['name']}" for d in found] or ["  none"]
    say = (f"I can see {len(found)} device{'' if len(found) == 1 else 's'} on your network, your router included. "
           "Check the list for anything you don't know." if found else "I can't see any devices on your network right now.")
    return say, "\n".join(lines), {"devices": found}


PUBLIC = ("Windows marks this network as public, so I won't list its devices. If it's your home, "
          "set it to private in Windows network settings and ask again.")


# ------------------------------------------------------------------ run one
def run(what: str, show=None, say_now=None) -> str:
    """Look, save the report, show it, and give back what to say."""
    if what == "safe":
        say, text, data = safety(safety_facts())
        title = "Is my laptop safe?"
    elif what == "vulnerabilities":
        if say_now:
            say_now("Okay. This takes about a minute.")
        programs = installed_programs()
        updated = safety_facts().get("updated") or ""
        say, text, data = vulnerabilities(programs, open_ports(), webcheck.look_up(known_products(programs), limit=4),
                                          updated)
        title = "Vulnerability check"
    elif what == "wifi":
        say, text, data = wifi(_run(["netsh", "wlan", "show", "networks", "mode=bssid"], encoding="oem"))        # the old DOS letters
        title = "Wi-Fi networks near me"
    elif what == "devices":
        if not network_is_private():                     # checked again: you may have moved since the question
            return PUBLIC
        say, text, data = devices(neighbours())
        title = "Devices on my network"
    else:
        return "I can't do that check."
    webcheck.save({"schema_version": webcheck.SCHEMA_VERSION, "check": what,
                   "checked_at": dt.datetime.now().isoformat(timespec="seconds"), **data},
                  f"laptop-{what}", f"{title}\n\n{text}")
    if show:
        show(title, f"{title}\n\n{text}")
        say += " The full report is on screen."
    return say
