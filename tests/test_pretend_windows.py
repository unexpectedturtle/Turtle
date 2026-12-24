"""Volume, music, keyboard light, apps, voice ID and screen reading, with a pretend Windows (nothing really changes)."""
import isolate  # noqa: F401  (keeps your real data safe; must come first)

import ctypes
import json
import os
import subprocess
import tempfile
import time
import types
from pathlib import Path

import numpy as np

import apps
import aura
import clip
import config
import laptop
import media
import pc
import screen
import speaker

time.sleep = lambda seconds: None                  # every module waits through the same function
UP, DOWN, MUTE = laptop.VK_VOLUME_UP, laptop.VK_VOLUME_DOWN, laptop.VK_VOLUME_MUTE


def presses(action):
    """The keys an action pressed (each press is key down + key up)."""
    isolate.touched.clear()
    said = action()
    keys = [t[0] for t in isolate.touched]
    assert len(keys) % 2 == 0 and keys[::2] == keys[1::2], "a key stayed down"
    return said, keys[::2]


# ------------------------------------------------------------------ volume
for asked, ups, says in ((40, 20, "40"), (0, 0, "0"), (100, 50, "100"), (250, 50, "100"), (-5, 0, "0")):
    said, keys = presses(lambda: laptop.set_volume(asked))
    assert keys == [DOWN] * 50 + [UP] * ups and said == f"Volume {says} percent.", (asked, keys, said)
assert presses(lambda: laptop.change_volume(10)) == ("Louder.", [UP] * 5)
assert presses(lambda: laptop.change_volume(-1)) == ("Quieter.", [DOWN])
for now, on, keys, words in ((False, True, [MUTE], "Muted"), (True, True, [], "Muted"), (True, False, [MUTE], "sound is on"), (False, False, [], "sound is on"), (None, True, [MUTE], "pressed")):
    laptop.is_muted = lambda: now
    said, pressed = presses(lambda: laptop.mute(on))
    assert pressed == keys and words in said, (now, on, pressed, said)
assert presses(lambda: media.media_key("next", 2))[1] == [media.KEYS["next"]] * 2

# ------------------------------------------------------------------ brightness never goes black
asked = []
laptop._powershell = lambda command: asked.append(command) or "done"
for wanted, gets in ((0, 10), (70, 70), (500, 100)):
    assert laptop.set_brightness(wanted) == f"Brightness {gets} percent." and f"Brightness={gets}}}" in asked[-1]
laptop._powershell = lambda command: "no such thing"
assert laptop.get_brightness() is None and laptop.change_brightness(10).startswith("Sorry")
assert laptop.set_brightness(50).startswith("Sorry")

# ------------------------------------------------------------------ performance modes: says only what it knows
for asus, windows, words in ((0, True, "mode on"), (None, True, "mode on"), (0, False, "can't confirm"), (None, False, "Sorry")):
    laptop._asus, laptop.set_power_overlay = lambda *a, **k: asus, lambda name: windows
    assert words in laptop.set_performance_mode("gaming"), (asus, windows)
assert "I can switch" in laptop.set_performance_mode("warp speed")
laptop._asus = lambda *a, **k: None

# ------------------------------------------------------------------ the keyboard light


class Hid:
    """A keyboard that remembers what it was told, or refuses."""
    def __init__(self, accepts=True): self.accepts, self.got = accepts, []

    def HidD_SetFeature(self, handle, data, length):
        self.got.append((handle, bytes(data)))
        return self.accepts is True or handle == self.accepts

    def HidD_GetFeature(self, handle, data, length): return False


closed = []
aura._kernel = types.SimpleNamespace(CloseHandle=closed.append)
aura._open = lambda path: {"broken": None}.get(path, path)
aura.interfaces = lambda: [("other", 0x19B6, 0x01, 8), ("broken", 0x19B6, 0xFF31, 64), ("one", 0x19B6, 0xFF31, 64), ("two", 0x19B6, 0xFF31, 64)]
aura._hid = Hid(accepts="two")
assert laptop.keyboard_light(9) == "Keyboard light high."
assert aura._hid.got[-1][1][:5] == bytes([0x5A, 0xBA, 0xC5, 0xC4, 3]) and len(aura._hid.got[-1][1]) == 64
assert {handle for handle, _ in aura._hid.got} == {"one", "two"} and closed == ["one", "two"]     # never the others
aura._hid.got.clear()
assert laptop.keyboard_light(0) == "Keyboard light off." and aura._hid.got[0][0] == "two"         # remembers which one works
assert laptop.keyboard_colour("red") == "Keyboard red." and laptop.keyboard_effect("rainbow") == "Keyboard rainbow."
assert "I know these" in laptop.keyboard_colour("dog") and laptop.keyboard_effect("explode").startswith("Sorry")
aura._hid = Hid(accepts=False)
assert laptop.keyboard_light(2).startswith("Sorry") and laptop.keyboard_colour("blue").startswith("Sorry")
aura.interfaces = lambda: 1 / 0
assert laptop.keyboard_light(2).startswith("Sorry")

# ------------------------------------------------------------------ which apps there are


def start_menu(output):
    apps._cache.update(apps={}, time=0.0)
    apps.subprocess = types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(stdout=output), CREATE_NO_WINDOW=0)
    return apps.installed_apps()


assert start_menu(json.dumps([{"Name": "Notion", "AppID": "N!1"}, {"Name": "Evil", "AppID": "https://evil.example"}, {"Name": None, "AppID": None}])) \
    == {"notion": "N!1"}
assert start_menu(json.dumps({"Name": "Only One", "AppID": "O!1"})) == {"only one": "O!1"}
# PowerShell itself, with a pretend Start menu: one name with a special letter used to leave Turtle without any app at all
pretend = "@([pscustomobject]@{Name='Notion';AppID='N!1'},[pscustomobject]@{Name=('M'+[char]0xFC+'zik '+[char]0x416);AppID='M!1'})"
apps.subprocess = types.SimpleNamespace(run=lambda command, **k: subprocess.run([*command[:-1], command[-1].replace("Get-StartApps", pretend)], **k),
                                        CREATE_NO_WINDOW=subprocess.CREATE_NO_WINDOW)
apps._cache.update(apps={}, time=0)
assert apps.installed_apps() == {"notion": "N!1", "m\u00fczik \u0436": "M!1"}
for damaged in ("", "not json", "[1, 2]", "null"):
    assert start_menu(damaged) == {}, damaged
    assert apps.open_app("notion").startswith("Sorry")
start_menu(json.dumps([{"Name": n, "AppID": n} for n in ("Notion", "Windows PowerShell", "Command Prompt", "Registry Editor", "Git Bash")]))
isolate.opened.clear()
for tool in ("powershell", "windows powershell", "command prompt", "registry editor", "git bash", "comand prompt"):
    assert apps.open_app(tool).startswith("Sorry"), tool
assert not isolate.opened
assert apps.open_app("my notion app") == "Opening Notion." and isolate.opened == [("startfile", "shell:AppsFolder\\Notion")]

# ------------------------------------------------------------------ Spotify and YouTube
# a real window that is never shown: its title arrives with all its letters (one "\u00fc" used to break "play", "pause" and "next song")
song = "M\u00fcsl\u00fcm G\u00fcrses - \u041f\u0435\u0441\u043d\u044f \u015e\u0259n"
user = ctypes.WinDLL("user32")
user.CreateWindowExW.restype = ctypes.c_void_p
user.CreateWindowExW.argtypes = [ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_ulong, *[ctypes.c_int] * 4, *[ctypes.c_void_p] * 4]
window = user.CreateWindowExW(0, "STATIC", song, 0, 0, 0, 10, 10, None, None, None, None)
mine = [title for handle, program, title in isolate.real_windows(hidden=True) if handle == window and program.startswith("python")]
assert mine == [song] and window not in [handle for handle, _, _ in isolate.real_windows()], mine
user.DestroyWindow(ctypes.c_void_p(window))

helpers = [(1, "spotify", "GDI+ Window (Spotify.exe)"), (2, "spotify", "Default IME"), (3, "spotify", "MSCTFIME UI"), (4, "chrome", "Queen - Live - YouTube")]
for title, playing in (("Spotify Premium", False), ("Advertisement", False), ("Queen - Bohemian Rhapsody", True), (song, True)):
    media.pc.windows = lambda hidden=False: [*helpers, (5, "spotify", title)] if hidden else []          # closed to the tray: hidden, but still playing
    assert media.spotify_title() == title and media.spotify_playing() is playing
media.pc.windows = lambda hidden=False: helpers
assert media.spotify_title() is None and media.spotify_playing() is False                                 # it isn't running
media.find_spotify_track = lambda query: ("a" * 22, "Bohemian Rhapsody")
media._press_enter_in_spotify = lambda: titles.pop(0) if len(titles) > 1 else None
titles = ["Spotify Premium", "Queen - Bohemian Rhapsody"]
media.spotify_title = lambda: titles[0]
assert media.play_music("bohemian rhapsody") == "Playing Bohemian Rhapsody by Queen on Spotify."
titles = ["Spotify Premium"]
assert "Press the green play button" in media.play_music("bohemian rhapsody")
assert presses(lambda: media.play_music(""))[1] == [media.KEYS["play_pause"]]
titles = ["Queen - Bohemian Rhapsody"]
assert presses(lambda: media.play_music(""))[1] == []                      # already playing: a press would pause it
titles = ["Adele - Hello"]                                                  # the old song goes on: don't say that the new one plays
assert "Press the green play button" in media.play_music("bohemian rhapsody"), media.play_music("bohemian rhapsody")
titles, find_track = ["Ed Sheeran - Shape of You"], media.find_spotify_track            # one word in common is not enough
media.find_spotify_track = lambda query: ("a" * 22, "Someone Like You")
assert "Press the green play button" in media.play_music("someone like you")
media.find_spotify_track = find_track
titles = ["Queen - Bohemian Rhapsody"]
assert media.play_music("bohemian rhapsody").startswith("Playing Bohemian Rhapsody by Queen")            # it was playing already
media.requests = types.SimpleNamespace(get=lambda *a, **k: types.SimpleNamespace(text='x"videoId":"abcdefghijk"y'))
config.BLOCKED_APPS, before = ["Spotify"], len(isolate.opened)              # "apps Turtle must never open" counts for music too
assert "on YouTube" in media.play_music("lofi") and not any("spotify" in str(what) for what in isolate.opened[before:]), isolate.opened[before:]
assert "blocked list" in media.play_music("") and len(isolate.opened) == before + 1
config.BLOCKED_APPS = []
assert media.play_music("lofi", app="youtube") == "Playing lofi on YouTube."
assert isolate.opened[-1] == ("browser", "https://www.youtube.com/watch?v=abcdefghijk")

config.BLOCKED_SITES = ["bad.example"]
for address in ("--load-extension=x", "file:///C:/secret", "javascript:alert(1)", "chrome://settings", "https://bad.example/x", "https://www.BAD.example",
                "https://user@bad.example"):
    try:
        media.open_in_browser(address)
    except ValueError:
        continue
    raise AssertionError(f"opened {address}")
isolate.opened.clear()
assert media.open_site("the youtube website") and media.open_site("bbc.com") and not media.open_site("my secret folder")
assert [url for _, url in isolate.opened] == ["https://www.youtube.com", "https://bbc.com"]

# ------------------------------------------------------------------ voice ID
seen = []
speaker.SIZE = 2                                             # the pretend voiceprints here have two numbers
voice = speaker.VoiceID.__new__(speaker.VoiceID)
voice.voiceprint, voice.look_again = None, 0.0
voice.session = types.SimpleNamespace(run=lambda names, feeds: seen.append(feeds["feats"].shape) or [np.array([[3.0, 4.0]])])
tone = (np.sin(np.arange(16000) / 5) * 8000).astype(np.int16)
assert voice.similarity(tone) == 1.0 and voice.enroll([tone[:100]]) == 0 and voice.voiceprint is None       # too short to learn from
assert voice.enroll([tone, tone, tone[:10]]) == 2 and speaker.VOICEPRINT.exists()
assert np.allclose(np.load(speaker.VOICEPRINT), [0.6, 0.8]) and voice.is_owner(tone)
import wave  # noqa: E402

speaker.SAMPLES.mkdir(parents=True, exist_ok=True)                       # a power cut damaged the voiceprint: it is made again from your recordings
for number, sound in enumerate((tone, tone, None)):
    with open(speaker.SAMPLES / f"{number}.wav", "wb") as file:
        if sound is not None:                                               # the last recording is empty: skipped
            with wave.open(file, "wb") as out:
                out.setnchannels(1), out.setsampwidth(2), out.setframerate(16000), out.writeframes(sound.astype(np.int16).tobytes())
for broken in (b"", b"\x93NUMPY\x01\x00v\x00", b"nonsense" * 50):
    speaker.VOICEPRINT.write_bytes(broken)
    voice.voiceprint = None
    voice.load_voiceprint()
    assert np.allclose(voice.voiceprint, [0.6, 0.8]) and np.allclose(np.load(speaker.VOICEPRINT), [0.6, 0.8]), broken
kernel = ctypes.WinDLL("kernel32", use_last_error=True)                  # another program holds the file: it is not damaged, so it stays as it is
kernel.CreateFileW.restype = ctypes.c_void_p
kernel.CloseHandle.argtypes = [ctypes.c_void_p]
np.save(speaker.VOICEPRINT, np.array([0.0, 1.0]))
handle = kernel.CreateFileW(str(speaker.VOICEPRINT), 0x80000000, 0, None, 3, 0, None)
voice.voiceprint = None
voice.load_voiceprint(tries=2)
assert np.allclose(voice.voiceprint, [0.6, 0.8]) and voice.look_again
assert voice.enroll([tone]) == 1                                            # it can't be saved now, but it works
kernel.CloseHandle(handle)
assert np.allclose(np.load(speaker.VOICEPRINT), [0.0, 1.0])
voice.look_again = 1.0
assert np.allclose(voice.voiceprint, [0.0, 1.0])                             # looked at again wherever it is used, not only in similarity()
voice.look_again = 1.0
assert abs(voice.similarity(tone) - 0.8) < 1e-6 and np.allclose(voice.voiceprint, [0.0, 1.0]) and not voice.look_again
speaker.VOICEPRINT.write_bytes(b"nonsense")
[path.unlink() for path in speaker.SAMPLES.glob("*.wav")]
voice.voiceprint = None
voice.load_voiceprint()                                                     # no recordings either: Turtle still starts, and you can teach it again
assert voice.voiceprint is None and voice.enroll([tone]) == 1
voice.session.run = lambda names, feeds: [np.array([[-4.0, 3.0]])]
assert not voice.is_owner(tone)
assert seen[0] == (1, 98, 80) and np.isfinite(speaker.fbank(np.zeros(50, np.int16))).all()

# ------------------------------------------------------------------ reading the screen leaves no picture behind
before = set(Path(tempfile.gettempdir()).glob("turtle-*.bmp"))
pictures = []


def reader(command, env=None, **kwargs):
    pictures.append(Path(env["TURTLE_PICTURE"]))
    assert pictures[-1].read_bytes() == b"BMpicture" and env["TURTLE_PICTURE"] not in " ".join(command)
    if len(pictures) == 2:
        raise subprocess.TimeoutExpired("powershell", 30)
    return types.SimpleNamespace(stdout=" Hello there \n")


screen.subprocess = types.SimpleNamespace(run=reader, CREATE_NO_WINDOW=0, SubprocessError=subprocess.SubprocessError)
assert screen.words_in(b"BMpicture") == "Hello there"
try:
    screen.words_in(b"BMpicture")
except subprocess.TimeoutExpired:
    pass
assert len(pictures) == 2 and not any(p.exists() for p in pictures)
assert set(Path(tempfile.gettempdir()).glob("turtle-*.bmp")) <= before

# ------------------------------------------------------------------ closing apps: never Windows' own, never the wrong one
opened = [(1, "chrome", "News - Google Chrome"), (2, "explorer", "word"), (3, "winword", "Letter - Word"), (4, "taskmgr", "Task Manager"),
          (5, "discord", "Friends - Discord"), (6, "notepad", "discord passwords.txt - Notepad")]
folders = [(7, "explorer", "Downloads - File Explorer"), (8, "explorer", "Program Manager"), (9, "explorer", ""), (10, "chrome", "File Explorer tips - Google Chrome")]
assert pc.matching("file explorer", folders) == pc.matching("explorer", folders) == [7]           # an open folder, never the desktop itself
assert pc.matching("word", opened) == [3] and pc.matching("chrome", opened) == [1] and pc.matching("discord", opened) == [5]
for never in ("explorer", "taskmgr", "windows security", "python", "svchost"):
    assert pc.matching(never, opened) == [], never

# ------------------------------------------------------------------ copied text for reading
assert clip.for_reading("See https://x.example/a?b=1 **now**\n\nNext") == "See a link now. Next."
assert len(clip.for_reading("A sentence here. " * 1000)) < clip.LONGEST_READ + 100
assert clip.other_letters("Привет, как дела?") and not clip.other_letters("Hello") and not clip.other_letters("123")
assert "".join(clip.pieces("One. Two! " * 200)).replace(" ", "") == ("One. Two! " * 200).replace(" ", "")
print("pretend windows: ok")
