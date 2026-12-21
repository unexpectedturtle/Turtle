"""
disk.py - "what is filling my disk?": free space, and the biggest folders in your user folder.

It only looks. It never deletes, moves or opens anything. Counting stops after a few seconds, so a
huge folder gives "more than" instead of making you wait.
"""

import os
import re
import shutil
import time
from pathlib import Path

BUDGET = 8.0                       # seconds for the whole count
CLOUD_ONLY = 0x1000 | 0x40000 | 0x400000      # offline, recall on open, recall on data access
FOLDERS = ("Downloads", "Desktop", "Documents", "Pictures", "Videos", "Music", "OneDrive", "AppData/Local/Temp")


def size_of(folder: Path, deadline: float):
    """(bytes, finished). Symbolic links and junctions are not followed."""
    total, stack = 0, [str(folder)]
    while stack:
        if time.monotonic() > deadline:
            return total, False
        try:
            with os.scandir(stack.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            info = entry.stat(follow_symlinks=False)
                            if getattr(info, "st_file_attributes", 0) & CLOUD_ONLY:
                                continue                # a OneDrive file that is only online takes no space here
                            total += info.st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total, True


def gigabytes(size: float) -> str:
    if size >= 1024 ** 3:
        return f"{size / 1024 ** 3:.1f} GB"
    return f"{max(1, round(size / 1024 ** 2))} MB"


def report(home: Path = None, budget: float = BUDGET) -> str:
    home = Path(home or Path.home())
    try:
        usage = shutil.disk_usage(home.anchor or str(home))
        drive = f"Drive {home.anchor[0].upper()}" if re.match(r"[A-Za-z]:", home.anchor or "") else "This disk"       # "C:\\" is not nice to hear
        words = [f"{drive} has {gigabytes(usage.free)} free of {gigabytes(usage.total)}."]
    except OSError:
        words = ["I couldn't read the free space."]
    deadline = time.monotonic() + budget
    sizes = []
    for name in FOLDERS:
        folder = home / name
        if folder.is_dir():
            size, done = size_of(folder, deadline)
            sizes.append((size, name.split("/")[-1], done))
    sizes = [s for s in sizes if s[0] >= 50 * 1024 ** 2 or not s[2]]
    sizes.sort(reverse=True)
    if sizes:
        top = ", ".join(f"{name} {'more than ' * (not done)}{gigabytes(size)}" for size, name, done in sizes[:4])
        words.append(f"Biggest folders: {top}. I only looked; I never delete anything.")
    else:
        words.append("None of your usual folders is big.")
    return " ".join(words)
