"""The disk check only reads: it never changes a file."""

import isolate  # noqa: F401  (keeps your real data safe; must come first)

import os
import tempfile
from pathlib import Path

import disk

home = Path(tempfile.mkdtemp(prefix="turtle-disk-"))
(home / "Downloads").mkdir()
(home / "Downloads" / "big.bin").write_bytes(b"x" * (80 * 1024 * 1024))
(home / "Videos").mkdir()
(home / "Videos" / "tiny.txt").write_text("hi")
(home / "Documents" / "deep" / "er").mkdir(parents=True)
(home / "Documents" / "deep" / "er" / "a.bin").write_bytes(b"y" * (60 * 1024 * 1024))
before = sorted(str(p) for p in home.rglob("*"))
text = disk.report(home, budget=5)
assert "Downloads 80 MB" in text and "Documents 60 MB" in text and "Videos" not in text, text
assert text.index("Downloads") < text.index("Documents") and "never delete" in text, text
assert sorted(str(p) for p in home.rglob("*")) == before and (home / "Downloads" / "big.bin").stat().st_size == 80 * 1024 * 1024
assert "more than" in disk.report(home, budget=-1) or "None of your usual" in disk.report(home, budget=-1)   # out of time: honest
assert "None of your usual" in disk.report(Path(tempfile.mkdtemp(prefix="turtle-empty-")), budget=2)
assert "free of" in disk.report()                                                                       # the real one runs
import tools
for words in ("what is filling my disk", "how much space do I have", "what's using my disk space", "disk space", "check my storage"):
    got = tools.quick_reply(words, remote=True)
    assert got and got[1] == [{"type": "disk"}], (words, got)
for words in ("delete my downloads", "clean my disk", "what is the space between words"):
    got = tools.quick_reply(words, remote=True)
    assert not got or got[1] != [{"type": "disk"}], (words, got)
print("disk check: all good")

# a OneDrive file that is only online (a "placeholder") is not counted: it takes no room on this disk
import types
real_scandir = disk.os.scandir
fake_info = types.SimpleNamespace(st_size=10 * 1024 ** 3, st_file_attributes=0x400000)
class FakeEntry:
    path, name = "x", "x"
    def is_symlink(self): return False
    def is_dir(self, follow_symlinks=False): return False
    def is_file(self, follow_symlinks=False): return True
    def stat(self, follow_symlinks=False): return fake_info
class FakeScan:
    def __enter__(self): return [FakeEntry()]
    def __exit__(self, *a): return False
disk.os.scandir = lambda path: FakeScan()
assert disk.size_of(home, 10 ** 12) == (0, True)
fake_info.st_file_attributes = 0
assert disk.size_of(home, 10 ** 12)[0] == 10 * 1024 ** 3
disk.os.scandir = real_scandir
print("disk check: online-only files ok")
