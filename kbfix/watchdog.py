"""Watchdog for the separate-keyboards mode.

All typing on the main keyboard passes through MultiFixer's input loop. If that loop ever hangs,
the keyboards would hang with it. A small second process watches a heartbeat the loop writes
about every 50 ms; if it stops for LIMIT seconds, the watchdog ends the app. Windows then closes
the Interception context and every keyboard works again.

Run as: python -m kbfix.watchdog <app pid>
"""
import ctypes
import mmap
import os
import struct
import subprocess
import sys
import time

from .core import stalled

LIMIT = 1.5             # seconds without a heartbeat
NAME = "KeyboardHitboxFixer.Heartbeat.{}"
# a release build (PyInstaller) keeps data/ next to the exe
ROOT = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "data", "logs", "watchdog.log")


class Heartbeat:
    """8 bytes of shared memory: time.monotonic() of the last loop pass; -1 = stopped on purpose."""

    def __init__(self, pid=None, create=True):
        self.mem = mmap.mmap(-1, 8, tagname=NAME.format(pid or os.getpid()))
        if create:
            self.write(0.0)

    def write(self, v):
        self.mem[:8] = struct.pack("<d", v)

    def read(self):
        return struct.unpack("<d", self.mem[:8])[0]

    def tick(self):
        self.mem[:8] = struct.pack("<d", time.monotonic())

    def stop(self):
        self.write(-1.0)


def start_watchdog():
    """Start the watchdog process for this app. Returns the Popen, or None if it could not start."""
    try:
        return subprocess.Popen(([sys.executable, "--watchdog"] if getattr(sys, "frozen", False)
                                else [sys.executable, "-m", "kbfix.watchdog"]) + [str(os.getpid())], cwd=ROOT,
                                creationflags=0x08000000)       # CREATE_NO_WINDOW
    except OSError:
        return None


def log(text, path=None):
    path = path or LOG
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")


def watch(pid, limit=LIMIT, log_path=None):
    k32 = ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    h = k32.OpenProcess(0x00100001, False, pid)          # SYNCHRONIZE | PROCESS_TERMINATE
    if not h:
        return
    beat = Heartbeat(pid, create=False)
    while k32.WaitForSingleObject(h, 200) == 0x102:      # WAIT_TIMEOUT: the app is still running
        b = beat.read()
        if b < 0:
            return
        if stalled(time.monotonic(), b, limit):
            log(f"input loop of pid {pid} silent for {time.monotonic() - b:.1f} s: ending the app so the "
                "keyboards are free again", log_path)
            k32.TerminateProcess(h, 3)
            return


if __name__ == "__main__":
    watch(int(sys.argv[1]))
