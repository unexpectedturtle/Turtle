"""
sysstats.py - reads how busy the laptop is: CPU, graphics card, memory, disk, battery, network.

Only Windows' own tools are used (no extra packages): Windows API calls through ctypes,
nvidia-smi for the NVIDIA graphics card, and netstat for network traffic.

    stats = SystemStats(); stats.start()
    stats.snapshot()   -> {"cpu": 12.5, "ram": 41.0, "gpu": 3, ...}

Try it:   python sysstats.py
"""

import ctypes
import os
import shutil
import subprocess
import threading
import time
import winreg
from collections import deque
from ctypes import wintypes

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def _run(args, timeout=5):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                              creationflags=NO_WINDOW).stdout
    except Exception:
        return ""


def cpu_name() -> str:
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except OSError:
        return "CPU"


class SystemStats:
    """Collects numbers in the background so the dashboard never freezes."""

    def __init__(self, interval=1.0, history=90, small=False):
        """small: only the processor, memory, battery and graphics card."""
        self.interval, self.small = interval, small
        self.lock = threading.Lock()
        self.data = {"cpu_name": cpu_name(), "cores": os.cpu_count() or 1}
        self.history = {key: deque([0.0] * history, maxlen=history) for key in ("cpu", "gpu", "ram", "down", "up")}
        self._last_cpu = None
        self._last_net = None
        self._running = None        # the stop switch of the loop that is running now

    # ----------------------------------------------------------------- readers
    def _cpu(self):
        idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
        value = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime  # noqa: E731
        now = (value(idle), value(kernel), value(user))
        percent = None
        if self._last_cpu:
            d_idle, d_kernel, d_user = (a - b for a, b in zip(now, self._last_cpu))
            total = d_kernel + d_user          # kernel time includes idle time
            percent = max(0.0, min(100.0, 100.0 * (total - d_idle) / total)) if total else 0.0
        self._last_cpu = now
        return percent

    def _memory(self):
        status = _MemoryStatus()
        status.dwLength = ctypes.sizeof(_MemoryStatus)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        total, free = status.ullTotalPhys, status.ullAvailPhys
        return 100.0 * (total - free) / total, (total - free) / 2**30, total / 2**30

    def _battery(self):
        status = _PowerStatus()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(status)):
            return None, None
        percent = status.BatteryLifePercent & 0xFF
        return (None if percent == 255 else percent), status.ACLineStatus == 1

    def _gpu(self):
        out = _run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
                    "--format=csv,noheader,nounits"])
        try:
            name, util, used, total, temp, power = [x.strip() for x in out.splitlines()[0].split(",")]
            number = lambda x: float(x) if x.replace(".", "", 1).isdigit() else None  # noqa: E731
            return {"gpu_name": name.replace("NVIDIA GeForce ", ""), "gpu": number(util) or 0.0,
                    "vram_used": (number(used) or 0) / 1024, "vram_total": (number(total) or 0) / 1024,
                    "gpu_temp": number(temp), "gpu_power": number(power)}
        except (IndexError, ValueError):
            return {}

    def _network(self):
        out = _run(["netstat", "-e"])
        for line in out.splitlines():
            parts = line.split()
            if parts and parts[0].lower() == "bytes" and len(parts) >= 3:
                now = (int(parts[1]), int(parts[2]), time.time())
                speed = (0.0, 0.0)
                if self._last_net:
                    seconds = max(0.1, now[2] - self._last_net[2])
                    speed = (max(0, now[0] - self._last_net[0]) / seconds / 1e6 * 8,   # megabits per second
                             max(0, now[1] - self._last_net[1]) / seconds / 1e6 * 8)
                self._last_net = now
                return speed
        return 0.0, 0.0

    def _top_apps(self, count=5):
        """The apps using the most memory right now, grouped by name."""
        out = _run(["tasklist", "/fo", "csv", "/nh"])
        totals = {}
        for line in out.splitlines():
            cells = [c.strip('"') for c in line.split('","')]
            if len(cells) >= 5:
                name = cells[0].removesuffix(".exe")
                kb = int("".join(ch for ch in cells[4] if ch.isdigit()) or 0)
                totals[name] = totals.get(name, 0) + kb
        top = sorted(totals.items(), key=lambda item: -item[1])[:count]
        return [(name, kb / 2**20) for name, kb in top]

    # ----------------------------------------------------------------- loop
    def refresh(self, slow=False, quick=False):
        """quick: only the processor, memory and battery (and the graphics card unless gpu is False)."""
        cpu = self._cpu()
        ram, ram_used, ram_total = self._memory()
        disk = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        battery, plugged = self._battery()
        down, up = (0.0, 0.0) if quick else self._network()           # netstat and tasklist are programs that Windows has to start each time
        update = {"cpu": cpu if cpu is not None else self.data.get("cpu", 0.0), "ram": ram,
                  "ram_used": ram_used, "ram_total": ram_total,
                  "disk": 100.0 * disk.used / disk.total, "disk_used": disk.used / 2**30,
                  "disk_total": disk.total / 2**30, "battery": battery, "plugged": plugged,
                  "down": down, "up": up, "uptime": ctypes.windll.kernel32.GetTickCount64() / 1000}
        if quick != "prime":
            graphics = self._gpu()
            update.update(graphics)
            if not graphics:                      # it stopped answering: no numbers of an hour ago
                with self.lock:
                    for key in [k for k in self.data if k.startswith(("gpu", "vram"))]:
                        del self.data[key]
        if not quick and (slow or "top" not in self.data):
            update["top"] = self._top_apps()
        with self.lock:
            self.data.update(update)
            for key in self.history:
                self.history[key].append(float(self.data.get(key) or 0.0))

    def start(self):
        if self._running:
            return
        stop = self._running = threading.Event()

        def loop():                 # the first numbers are read here too, so no window ever freezes
            ticks = 0
            while not stop.is_set():
                try:
                    self.refresh(slow=ticks % 5 == 0, quick=self.small)
                except Exception:
                    pass
                ticks += 1
                stop.wait(self.interval)
        threading.Thread(target=loop, daemon=True, name="system-stats").start()

    def stop(self):
        if self._running:
            self._running.set()
            self._running = None

    def snapshot(self):
        with self.lock:
            return dict(self.data), {key: list(values) for key, values in self.history.items()}


def quick_summary() -> str:
    """The answer to "how is my laptop doing?" in about a second: the first reading only starts the
    processor clock, so it skips the slow graphics-card and busy-apps lookups."""
    stats = SystemStats()
    stats.refresh(quick="prime")
    time.sleep(0.5)
    stats.refresh(quick=True)
    return summary_sentence(stats.snapshot()[0])


def summary_sentence(data) -> str:
    """A short spoken summary, e.g. for 'how is my laptop doing?'."""
    parts = [f"Processor at {data.get('cpu', 0):.0f} percent", f"memory {data.get('ram', 0):.0f} percent"]
    if data.get("gpu") is not None and "gpu_name" in data:
        parts.append(f"graphics card {data['gpu']:.0f} percent")
    if data.get("battery") is not None:
        parts.append(f"battery {data['battery']} percent" + (", charging" if data.get("plugged") else ""))
    return ", ".join(parts) + "."


if __name__ == "__main__":
    stats = SystemStats()
    stats.start()
    time.sleep(2.2)
    data, _ = stats.snapshot()
    for key, value in data.items():
        print(f"{key:12} {value}")
    print(summary_sentence(data))
