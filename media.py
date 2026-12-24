"""
media.py - music and web browsing: the "hands" for Spotify, YouTube and Chrome.

  * play_music("believer imagine dragons")      -> plays it (Spotify or YouTube)
  * play_music("")                               -> resumes your music in Spotify
  * media_key("next")                            -> next / previous / pause / volume
  * open_site("youtube"), google("cheap flights"), youtube("lofi beats")

All free: no API keys. Songs are found with a normal web search, and the music app is
controlled with the same media keys as your keyboard's play/pause button.

Try it:   python media.py "lofi beats"
"""

import ctypes
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import webbrowser

import requests

import config
import online
import pc

# --------------------------------------------------------------------------- the browser
CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

# Everyday names for websites -> their address.
SITES = {
    "youtube": "https://www.youtube.com",
    "youtube music": "https://music.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "google maps": "https://maps.google.com",
    "maps": "https://maps.google.com",
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "google docs": "https://docs.google.com",
    "google translate": "https://translate.google.com",
    "translate": "https://translate.google.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "github": "https://github.com",
    "my github": "https://github.com/unexpectedturtle",
    "netflix": "https://www.netflix.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "tiktok": "https://www.tiktok.com",
    "reddit": "https://www.reddit.com",
    "linkedin": "https://www.linkedin.com",
    "whatsapp": "https://web.whatsapp.com",             # only without the WhatsApp app, or when you say "WhatsApp Web"
    "whatsapp web": "https://web.whatsapp.com",
    "web whatsapp": "https://web.whatsapp.com",
    "telegram": "https://web.telegram.org",
    "wikipedia": "https://www.wikipedia.org",
    "amazon": "https://www.amazon.com",
    "spotify web": "https://open.spotify.com",
    "weather": "https://www.google.com/search?q=weather",
    "new tab": "chrome://newtab",
    "a new tab": "chrome://newtab",
}


class Blocked(ValueError):
    """You put this website on your blocked list."""


def site_of(name: str) -> str:
    """'YouTube' -> 'youtube.com', the address of a site known by name ('' for others, and for one page of a bigger site)."""
    import urllib.parse
    parts = urllib.parse.urlsplit(SITES.get(name.lower().strip(), ""))
    return "" if parts.path.strip("/") or parts.query or parts.scheme == "chrome" else (parts.hostname or "").removeprefix("www.")


def _blocked_by(host: str) -> str:
    """What on your lists blocks this address, or ''. "www.tiktok.com" there means all of tiktok.com, and so does the name TikTok among the apps."""
    host = host.lower().strip(".")
    listed = [(site, site.lower().strip(". ").removeprefix("www.")) for site in getattr(config, "BLOCKED_SITES", [])]
    listed += [(name, site_of(name)) for name in getattr(config, "BLOCKED_APPS", [])]
    return next((name for name, site in listed if site and (host == site or host.endswith("." + site))), "")


def open_in_browser(url: str):
    """Open a web address in Chrome (a new tab if Chrome is already open), else the default browser."""
    if not (url.startswith(("https://", "http://")) or url == "chrome://newtab"):
        raise ValueError("Only normal web addresses can be opened.")   # never a Chrome option like --flag
    import urllib.parse
    blocked = _blocked_by(urllib.parse.urlsplit(url).hostname or "")
    if blocked:
        raise Blocked(f"{blocked} is on your blocked list, so I didn't open it.")
    chrome = next((p for p in CHROME_PATHS if os.path.exists(p)), None) or shutil.which("chrome")
    if chrome:
        subprocess.Popen([chrome, url], creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        webbrowser.open(url)


def open_site(name: str) -> str:
    """'youtube' -> opens YouTube. Also accepts addresses like 'bbc.com'."""
    key = name.lower().strip().removeprefix("the ").removesuffix(" website").removesuffix(" site").strip()
    url = SITES.get(key)
    if url is None and re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", key):
        url = "https://" + key
    if url is None:
        return ""
    open_in_browser(url)
    return f"Opening {name}."


def google(query: str) -> str:
    open_in_browser("https://www.google.com/search?q=" + urllib.parse.quote_plus(query))
    return f"Here's Google for {query}."


def youtube(query: str) -> str:
    open_in_browser("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(query))
    return f"Here's YouTube for {query}."


# --------------------------------------------------------------------------- media keys
KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2,
        "mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF}


def media_key(name: str, times: int = 1):
    """Press a media key (like the ones on your keyboard) - works with Spotify, YouTube, etc."""
    code = KEYS[name]
    for _ in range(times):
        with pc.own_keys():
            ctypes.windll.user32.keybd_event(code, 0, 0, 0)        # key down
            ctypes.windll.user32.keybd_event(code, 0, 2, 0)        # key up
        time.sleep(0.05)


# --------------------------------------------------------------------------- Spotify
def spotify_title():
    """Spotify's window title: 'Spotify Free'/'Spotify Premium' when paused, 'Artist - Song' when playing.
    Returns None if Spotify isn't running."""
    titles = [title for _, program, title in pc.windows(hidden=True) if program == "spotify"
              and not title.startswith(("GDI+ ", "Default IME", "MSCTFIME"))]             # Windows' own little helpers
    return next((title for title in titles if " - " in title), titles[0] if titles else None)


def spotify_playing() -> bool:
    title = spotify_title()
    return bool(title) and " - " in title


def _wait_for_spotify(seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        if spotify_title():
            return True
        time.sleep(0.5)
    return False


def find_spotify_track(query: str):
    """Find a song's Spotify ID with a normal web search (no Spotify account or key needed)."""
    try:
        return online.within(config.ONLINE_SECONDS, _search_spotify, query)
    except Exception:
        return None, None


def _search_spotify(query: str):
    from ddgs import DDGS
    searches = [f"{query} site:open.spotify.com/track", f"{query} spotify song", f"spotify track {query}"]
    for search in searches:
        try:
            for result in DDGS().text(search, max_results=10):
                m = re.search(r"open\.spotify\.com/(?:intl-\w+/)?track/([A-Za-z0-9]{22})", result.get("href", ""))
                if m:
                    name = re.split(r" - (?:song|Song)|\s\|\s", result.get("title", ""))[0].strip()
                    return m.group(1), name
        except Exception:
            continue
    return None, None


def find_youtube_video(query: str):
    """Return the address of the first YouTube video for a search, or None."""
    try:
        return online.within(config.ONLINE_SECONDS, _search_youtube, query)
    except Exception:
        return None


def _search_youtube(query: str):
    try:
        html = requests.get("https://www.youtube.com/results",
                            params={"search_query": query, "hl": "en"},
                            headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"},
                            timeout=8).text
        m = re.search(r'"videoId":"([\w-]{11})"', html)
        if m:
            return f"https://www.youtube.com/watch?v={m.group(1)}"
    except Exception:
        pass
    try:
        from ddgs import DDGS
        for video in DDGS().videos(query, max_results=5):
            m = re.match(r"https://(?:www\.)?youtube\.com/watch\?v=([\w-]{11})(?![\w-])", str(video.get("content")))          # the site itself
            if m:
                return f"https://www.youtube.com/watch?v={m[1]}"
    except Exception:
        pass
    return None


def play_music(query: str = "", app: str = "spotify") -> str:
    """
    Play something. Returns a sentence for Turtle to say.
      query ""            -> open Spotify and press play (carries on with your last music)
      app "spotify"       -> find the song and play it in the Spotify app
      app "youtube"       -> find the video and play it in Chrome
    """
    query = query.strip()
    if app == "youtube" and query:
        url = find_youtube_video(query)
        if not url:
            import brain
            if not brain.internet_available():
                return "I can't reach the internet right now, so I can't find that song."
            return youtube(query)
        open_in_browser(url)            # YouTube starts playing a watch page by itself
        return f"Playing {query} on YouTube."

    import apps
    if apps.is_blocked("spotify"):
        return play_music(query, app="youtube") if query else "Spotify is on your blocked list, so I didn't open it."
    already_open = spotify_title() is not None
    if not query:
        if not already_open:
            try:
                os.startfile("spotify:")
            except OSError:
                return "Sorry, I can't open Spotify on this laptop."
            if not _wait_for_spotify():
                return "Spotify didn't open in time. Please try again in a moment."        # pressing play now could stop something else
            time.sleep(2.5)             # give it a moment to load your last song
        if not spotify_playing():
            media_key("play_pause")
        return "Playing your music on Spotify."

    track_id, name = find_spotify_track(query)
    if not track_id:
        # Couldn't find it on Spotify - YouTube almost always has it.
        return play_music(query, app="youtube")
    before = spotify_title()
    # Opening "spotify:track:<id>" shows the song; adding it as the "context" and pressing
    # play starts it. Spotify starts it by itself when it wasn't playing anything yet.
    try:
        os.startfile(f"spotify:track:{track_id}")
    except OSError:                     # Spotify isn't installed
        return play_music(query, app="youtube")
    if not _wait_for_spotify():
        return f"I asked Spotify to open {name or query}, but it didn't open in time. Please try again in a moment."
    time.sleep(3 if not already_open else 1.5)
    title = spotify_title() or ""
    if title == before or " - " not in title:
        # Not playing the new song yet: press Enter on the song page, which plays it.
        _press_enter_in_spotify()
        time.sleep(1.5)
        title = spotify_title() or ""
    song = set(re.findall(r"\w+", re.split(r" - | \(", title)[min(1, title.count(" - "))].lower()))             # without "- Remastered 2011"
    wanted = set(re.findall(r"\w+", f"{name} {query}".lower()))
    if " - " in title and (title != before or len(song & wanted) * 2 > len(song)):       # not the old song that just goes on
        return f"Playing {title.split(' - ', 1)[1]} by {title.split(' - ', 1)[0]} on Spotify."
    return f"I've opened {name or query} in Spotify. Press the green play button if it doesn't start."


def _press_enter_in_spotify():
    """Bring Spotify to the front and press Enter (plays the highlighted song)."""
    user32 = ctypes.windll.user32
    found = [handle for handle, program, _ in pc.windows() if program == "spotify"]
    if found:
        user32.SetForegroundWindow(ctypes.c_void_p(found[0]))
        time.sleep(0.4)
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        if user32.GetForegroundWindow() != found[0]:
            return             # Windows kept another window in front: Enter could send a message there
        import keyboard
        with pc.own_keys():
            keyboard.send("enter")


if __name__ == "__main__":
    import sys
    what = " ".join(sys.argv[1:])
    print("Spotify window:", spotify_title())
    print("YouTube:", find_youtube_video(what or "lofi hip hop"))
    print("Spotify track:", find_spotify_track(what or "Believer Imagine Dragons"))
    print(json.dumps(SITES.get("youtube")))
