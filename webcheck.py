"""
webcheck.py - a polite security check of a website you own, or may check.

It looks at what the site sends to every visitor: the front page (and where it redirects to), over
HTTP and HTTPS, one request at a time with a pause between them. It never attacks, logs in,
guesses passwords or looks for hidden pages. Turtle asks for permission first and keeps a record.

Say:      "Hey Turtle, check the security of example dot com"
Or try:   python webcheck.py example.com      (only your own site!)
"""

import datetime as dt
import http.client
import json
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse

import requests

import config

SCHEMA_VERSION = 1              # goes to 2, 3... only when the report's format changes
PAUSE = 1.0                     # seconds between requests to the site
NVD_PAUSE = 6.5                 # the free database allows 5 questions in 30 seconds
NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
# Products whose version can be looked up: how the database names them.
CPE = {"nginx": "f5:nginx", "apache": "apache:http_server", "php": "php:php", "openssl": "openssl:openssl",
       "microsoft-iis": "microsoft:internet_information_services", "wordpress": "wordpress:wordpress",
       "jquery": "jquery:jquery"}
ADDRESS = r"(?:(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,24}(?::\d{2,5})?(?:/\S*)?|localhost(?::\d{2,5})?)"
_one_at_a_time = threading.Lock()


def parse(t: str):
    """"check the security of example dot com" -> an action. Anything else -> None."""
    t = re.sub(r"\s+dot\s+", ".", t.lower()).strip(" .!?")
    t = re.sub(r"\s+(com|org|net|io|dev|uk|edu|az|no|co)\b", r".\1", t)      # "example com"
    m = (re.fullmatch(rf"(?:(?:can|could) you )?(?:please )?(?:check|test|scan)(?: the| my)?(?: web ?site)? security (?:of|on|for) "
                      rf"(?:(?:the|my) (?:web ?site|site) )?({ADDRESS})", t)
         or re.fullmatch(rf"(?:(?:can|could) you )?(?:please )?(?:security[- ]check|scan|check)(?: the| my)? (?:web ?site|site) ({ADDRESS})"
                         rf"(?: security| for security)?", t)
         or re.fullmatch(rf"(?:(?:can|could) you )?(?:please )?(?:do a |run a )?security[- ]check (?:of |on |for )?({ADDRESS})", t))
    return {"type": "webcheck", "url": m.group(1)} if m else None


def host_of(address: str):
    """('example.com', None) from whatever was said or typed; a port only if one was given."""
    parts = urllib.parse.urlsplit(address if "://" in address else "//" + address)
    try:
        return (parts.hostname or "").lower(), parts.port
    except ValueError:
        return "", None


# ------------------------------------------------------------------ talking to the site
def fetch(scheme, host, port, path="/", verify=True):
    """One GET. Returns (status, headers, start of the page, TLS facts)."""
    tls = {}
    if scheme == "https":
        context = ssl.create_default_context()
        if not verify:
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        connection = http.client.HTTPSConnection(host, port or 443, timeout=10, context=context)
    else:
        connection = http.client.HTTPConnection(host, port or 80, timeout=10)
    try:
        connection.connect()
        if scheme == "https":
            certificate = connection.sock.getpeercert() or {}
            tls = {"version": connection.sock.version(), "expires": certificate.get("notAfter"),
                   "issuer": dict(x[0] for x in certificate.get("issuer", ())).get("organizationName")}
        connection.request("GET", path, headers={"User-Agent": "Turtle-security-check", "Accept": "text/html"})
        answer = connection.getresponse()
        body = answer.read(200_000).decode("utf-8", "replace")
        return answer.status, [(k.lower(), v) for k, v in answer.getheaders()], body, tls
    finally:
        connection.close()


def same_site(first: str, other: str) -> bool:
    base = first.removeprefix("www.")
    return other == base or other.endswith("." + base)


def follow(scheme, host, port, verify=True):
    """Follow redirects, but never to somebody else's site."""
    hops, target = [], (scheme, host, port, "/")
    for _ in range(5):
        status, headers, body, tls = fetch(*target, verify=verify)
        location = dict(headers).get("location")
        hops.append({"url": urllib.parse.urlunsplit((target[0], target[1] + (f":{target[2]}" if target[2] else ""),
                                                     target[3], "", "")), "status": status})
        if status not in (301, 302, 303, 307, 308) or not location:
            break
        try:
            following = urllib.parse.urlsplit(urllib.parse.urljoin(hops[-1]["url"], location))
            following.port
        except ValueError:
            hops.append({"url": location[:150], "status": "a broken address: not followed"})
            break
        if following.scheme not in ("http", "https") or not same_site(host, following.hostname or ""):
            hops.append({"url": f"{following.scheme}://{following.hostname}", "status": "another site: not followed"})
            break
        target = (following.scheme, following.hostname, following.port, urllib.parse.quote(
            (following.path or "/") + (f"?{following.query}" if following.query else ""), safe="/?%:@!$&'()*+,;=~-._[]"))
        time.sleep(PAUSE)
    return hops, status, headers, body, tls


# ------------------------------------------------------------------ what the answers mean
def check_headers(headers, https: bool) -> list:
    one = dict(headers)
    found = []

    def add(name, ok, detail, advice=""):
        found.append({"check": name, "status": "ok" if ok else "missing", "detail": detail, "advice": "" if ok else advice})

    hsts = one.get("strict-transport-security", "")
    age = re.search(r"max-age=(\d{1,20})", hsts)
    add("HSTS", bool(https and age and int(age.group(1)) > 0), hsts or "not sent",
        "Send Strict-Transport-Security: max-age=31536000 over HTTPS.")
    policy = one.get("content-security-policy", "")
    add("Content-Security-Policy", bool(policy), policy[:200] or "not sent",
        "Add a Content-Security-Policy to limit where scripts may come from.")
    framing = one.get("x-frame-options", "")
    add("Clickjacking protection", bool(framing) or "frame-ancestors" in policy, framing or "no X-Frame-Options or frame-ancestors",
        "Send X-Frame-Options: DENY, or frame-ancestors in the policy.")
    sniff = one.get("x-content-type-options", "")
    add("X-Content-Type-Options", sniff.lower().strip() == "nosniff", sniff or "not sent", "Send X-Content-Type-Options: nosniff.")
    referrer = one.get("referrer-policy", "")
    add("Referrer-Policy", bool(referrer), referrer or "not sent", "Send Referrer-Policy: strict-origin-when-cross-origin.")
    for key, value in headers:
        if key != "set-cookie":
            continue
        name = value.split("=", 1)[0].strip()                # the name only: never keep a cookie's value
        flags = {part.strip().split("=")[0].lower() for part in value.split(";")[1:]}
        lacking = [label for flag, label in (("secure", "Secure"), ("httponly", "HttpOnly"), ("samesite", "SameSite"))
                   if flag not in flags]
        add(f"Cookie {name}", not lacking, "flags fine" if not lacking else "missing " + ", ".join(lacking),
            "Set these flags on the cookie.")
    return found


def fingerprint(headers, body) -> list:
    """What the site seems to be built with, and how sure we can be."""
    found = {}

    def add(product, version, confidence, evidence):
        key = product.lower()
        if key not in found or (version and not found[key]["version"]):
            found[key] = {"product": product, "version": version, "confidence": confidence, "evidence": evidence}

    for key, value in headers:
        if key in ("server", "x-powered-by"):
            for product, version in re.findall(r"([A-Za-z][A-Za-z0-9._-]*)(?:/(\d+(?:\.\d+)+))?", re.sub(r"\(.*?\)", "", value)):
                add(product, version or None, "high" if version else "medium", f"{key}: {value[:80]}")
    m = re.search(r"<meta[^>]+name=[\"']generator[\"'][^>]+content=[\"']([A-Za-z][\w .-]*?)(?: (\d+(?:\.\d+)+))?[\"']", body, re.I)
    if m:
        add(m.group(1).strip(), m.group(2), "medium", "the page says what generated it")
    if "/wp-content/" in body:
        add("WordPress", None, "low", "the page loads files from wp-content")
    m = re.search(r"jquery[-.]?(\d+\.\d+\.\d+)(?:\.min)?\.js", body, re.I)
    if m:
        add("jQuery", m.group(1), "medium", "the name of a script file")
    return list(found.values())


def candidates(product: str, version: str):
    """Known weaknesses listed for this version in the free NVD database. Only *candidates*."""
    # cpeName matches this exact version. (virtualMatchString also gave weaknesses of far older ones.)
    answer = requests.get(NVD_URL, params={"cpeName": f"cpe:2.3:a:{CPE[product.lower()]}:{version}:*:*:*:*:*:*:*",
                                           "resultsPerPage": 200}, timeout=30)
    if answer.status_code == 404:
        return {"product": product, "version": version, "error": "the database doesn't know this version"}
    answer.raise_for_status()
    data = answer.json()
    found, ours = [], f"cpe:2.3:a:{CPE[product.lower()]}:"
    for entry in data.get("vulnerabilities", []):
        cve = entry["cve"]
        # The search also gives flaws in other software that merely runs on this program: skip those.
        if not any(match.get("vulnerable") and match.get("criteria", "").startswith(ours)
                   for setup in cve.get("configurations", []) for node in setup.get("nodes", [])
                   for match in node.get("cpeMatch", [])):
            continue
        score = max((m.get("cvssData", {}).get("baseScore", 0)
                     for metrics in cve.get("metrics", {}).values() for m in metrics), default=0)
        text = next((d["value"] for d in cve.get("descriptions", []) if d.get("lang") == "en"), "")
        found.append({"id": cve["id"], "score": score, "about": " ".join(text.split())[:200]})
    found.sort(key=lambda c: -c["score"])
    return {"product": product, "version": version, "total": len(found), "worst": found[:5]}


def look_up(products, limit=3, say=lambda words: None) -> list:
    """Ask the database about each product with a known version, slowly."""
    results, asked = [], 0
    for item in products:
        if asked == limit or not item.get("version") or item["product"].lower() not in CPE:
            continue
        if asked:
            time.sleep(NVD_PAUSE)
        asked += 1
        try:
            results.append(candidates(item["product"], item["version"]))
        except Exception:
            results.append({"product": item["product"], "version": item["version"], "error": "the database didn't answer"})
    return results


# ------------------------------------------------------------------ the whole check
def inspect(host: str, port=None, scheme=None) -> dict:
    """Look at one site. `port` and `scheme` are for a test server; normally both HTTP and HTTPS."""
    report = {"schema_version": SCHEMA_VERSION, "site": host, "checked_at": dt.datetime.now().isoformat(timespec="seconds"),
              "note": "Only what the site sends to every visitor was looked at.", "problems": []}
    seen = {}
    for kind in ([scheme] if scheme else ["https", "http"]):
        try:
            try:
                seen[kind] = follow(kind, host, port)
            except ssl.SSLCertVerificationError as error:
                report["problems"].append(f"The certificate is not trusted: {error.verify_message}")
                seen[kind] = follow(kind, host, port, verify=False)
        except (OSError, http.client.HTTPException, ValueError) as error:
            report[kind] = {"error": str(error)[:150]}
        else:
            hops, status, _, _, tls = seen[kind]
            report[kind] = {"status": status, "redirects": hops, **({"tls": tls} if tls else {})}
        time.sleep(PAUSE)
    main = seen.get("https") or seen.get("http")
    if not main:
        report["error"] = "I couldn't reach the site."
        return report
    _, _, headers, body, tls = main
    if "http" in seen and not scheme:
        final = seen["http"][0][-1]["url"]
        if not final.startswith("https://"):
            report["problems"].append("HTTP does not redirect to HTTPS.")
    if "https" not in seen and not scheme:
        report["problems"].append("HTTPS does not work.")
    if tls.get("version") in ("TLSv1", "TLSv1.1"):
        report["problems"].append(f"Old encryption: {tls['version']}.")
    if tls.get("expires"):
        days = int((ssl.cert_time_to_seconds(tls["expires"]) - time.time()) // 86400)
        report["certificate_days_left"] = days
        if days < 21:
            report["problems"].append(f"The certificate runs out in {days} days.")
    report["controls"] = check_headers(headers, main is seen.get("https"))
    report["technologies"] = fingerprint(headers, body)
    return report


def as_text(report) -> str:
    lines = [f"Security check of {report['site']}  -  {report['checked_at']}", report["note"], ""]
    if report.get("error"):
        return "\n".join(lines + [report["error"]])
    for kind in ("https", "http"):
        part = report.get(kind)
        if part:
            lines.append(f"{kind.upper()}: " + (part.get("error") or
                         "  >  ".join(f"{h['url']} ({h['status']})" for h in part["redirects"])))
            tls = part.get("tls")
            if tls:
                lines.append(f"  {tls['version']}, certificate from {tls.get('issuer') or 'unknown'}, ends {tls.get('expires') or 'unknown'}")
    lines += ["", "PROBLEMS"] + ([f"  - {p}" for p in report["problems"]] or ["  none found"])
    lines += ["", "PROTECTIONS"]
    for c in report["controls"]:
        lines.append(f"  [{'ok' if c['status'] == 'ok' else 'MISSING'}] {c['check']}: {c['detail']}")
        if c["advice"]:
            lines.append(f"       {c['advice']}")
    lines += ["", "BUILT WITH (a guess from what the site shows)"]
    lines += [f"  - {t['product']} {t['version'] or ''} ({t['confidence']} confidence: {t['evidence']})"
              for t in report["technologies"]] or ["  nothing recognised"]
    if report.get("candidates"):
        lines += ["", "POSSIBLE WEAKNESSES (candidates only: a version number alone proves nothing)"]
        for c in report["candidates"]:
            lines.append(f"  {c['product']} {c['version']}: " + (c.get("error") or f"{c['total']} listed"))
            lines += [f"    {w['id']} (score {w['score']}): {w['about']}" for w in c.get("worst", [])]
        lines.append("\nThis product uses data from the NVD API but is not endorsed or certified by the NVD.")
    return "\n".join(lines)


def summary(report) -> str:
    """Two or three spoken sentences."""
    if report.get("error"):
        return report["error"]
    missing = [c["check"] for c in report["controls"] if c["status"] != "ok"]
    words = [f"I checked {report['site']}."] + report["problems"][:2]
    more = len(report["problems"]) - 2
    if more > 0:
        words.append(f"And {more} more problem{'s' if more != 1 else ''} in the full report.")
    words.append(f"{len(missing)} protection{'s are' if len(missing) != 1 else ' is'} missing: {', '.join(missing[:3])}."
                 if missing else "All the protections I look for are there.")
    sure = {"high": "the server says so", "medium": "fairly sure", "low": "only a guess"}
    built = [f"{t['product']}{' ' + t['version'] if t['version'] else ''} ({sure[t['confidence']]})"
             for t in report.get("technologies", [])[:3]]
    if built:
        words.append(f"It seems to run {', '.join(built)}.")
    known = [c for c in report.get("candidates", []) if c.get("total")]
    if known:
        words.append(f"{known[0]['product']} {known[0]['version']} has {known[0]['total']} listed weaknesses to check; "
                     "that alone proves nothing.")
    return " ".join(words)


MEANING = {
    "HSTS": "HSTS tells browsers to always use the secure version of your site, so nobody can trick a visitor into the unsecure one.",
    "Content-Security-Policy": "A Content-Security-Policy lists where scripts may come from, which stops most script injection attacks.",
    "Clickjacking protection": "Without clickjacking protection, another site can hide yours in an invisible frame and trick visitors into clicking on it.",
    "X-Content-Type-Options": "X-Content-Type-Options stops browsers from guessing file types, which attackers can abuse to run a harmful file.",
    "Referrer-Policy": "A Referrer-Policy limits how much of your site's address is shared with other sites when visitors click away.",
    "Cookie": "A cookie without all its flags can be stolen by scripts, sent over an unsecure connection, or used by other sites. "
              "Secure, HttpOnly and SameSite close those doors.",
}


def explain_last() -> str:
    """The newest website report, in plain words: what each missing protection means."""
    folder = config.DATA_DIR / "reports"
    files = sorted(folder.glob("web-*.json"), key=lambda f: (f.stem[-15:], f.stat().st_mtime)) if folder.is_dir() else []     # by date, not by site
    if not files:
        return "I haven't checked a website yet. Say, check the security of, and the address."
    try:
        report = json.loads(files[-1].read_text(encoding="utf-8"))
        controls = report.get("controls") or []
    except (OSError, ValueError, AttributeError, RecursionError):
        return "I couldn't read the last report."
    missing = [c for c in controls if isinstance(c, dict) and c.get("status") != "ok"]
    site = str(report.get("site") or "the site")
    if report.get("error") or not controls:
        return f"In the last check I couldn't reach {site}, so I can't say how safe it is."
    if not missing:
        return f"In the last check of {site}, every protection I look for was there. Nothing to fix."
    said = []
    for c in missing[:4]:
        name = str(c.get("check", ""))
        said.append(MEANING.get("Cookie" if name.startswith("Cookie") else name, f"{name} is missing.")
                    + (f" Fix: {c['advice']}" if c.get("advice") else ""))
    more = len(missing) - 4
    return f"In the last check of {site}, {len(missing)} protection{'s were' if len(missing) != 1 else ' was'} missing. " \
           + " ".join(said) + (f" And {more} more in the full report." if more > 0 else "")


def save(report, kind: str, text: str):
    """data/reports/: the report as JSON (for programs) and as text (for you). Returns the text file."""
    folder = config.DATA_DIR / "reports"
    folder.mkdir(exist_ok=True)
    name = re.sub(r"[^a-z0-9.-]", "_", f"{kind}-{dt.datetime.now():%Y%m%d-%H%M%S}")
    (folder / f"{name}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (folder / f"{name}.txt").write_text(text, encoding="utf-8")
    return folder / f"{name}.txt"


def record(host: str, said: str):
    """Keep a note of every check, and of the words that allowed it."""
    with open(config.DATA_DIR / "webcheck_record.txt", "a", encoding="utf-8") as file:
        file.write(f"{dt.datetime.now().isoformat(timespec='seconds')}  {host}  permission: {said!r}\n")


def run(address: str, said: str, show=None) -> str:
    """Permission has been given: check, save, show, and give back what to say."""
    host, port = host_of(address)
    if not host:
        return "Sorry, I didn't catch the site's address."
    if not _one_at_a_time.acquire(blocking=False):
        return "I'm still checking another site."
    try:
        record(host, said)
        report = inspect(host, port)
        report["candidates"] = look_up(report.get("technologies", []))
        text = as_text(report)
        save(report, f"web-{host}", text)
        if show:
            show(f"Security check: {host}", text)
        return summary(report) + " The full report is on screen." if show else summary(report)
    finally:
        _one_at_a_time.release()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Use: python webcheck.py your-site.com")
    if input(f"Is {sys.argv[1]} your site, or do you have permission? (yes/no) ").strip().lower() != "yes":
        sys.exit("Not checked.")
    run(sys.argv[1], "yes", show=lambda title, text: print(text))
