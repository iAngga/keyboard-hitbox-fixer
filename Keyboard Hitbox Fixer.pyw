"""Double-click to start (no console window)."""
import ctypes
import os
import sys

ROOT = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
if sys.argv[1:2] == ["--watchdog"]:          # release build: the exe is also its own watchdog
    from kbfix.watchdog import watch
    watch(int(sys.argv[2]))
    sys.exit(0)
sys.stdout = sys.stderr = open(os.path.join(ROOT, "data", "crash.log"), "a", encoding="utf-8")

# One instance only: two would hook the keyboard twice and add extra virtual pads.
ctypes.windll.kernel32.CreateMutexW(None, False, "KeyboardHitboxFixer.SingleInstance")
if ctypes.windll.kernel32.GetLastError() == 183:      # ERROR_ALREADY_EXISTS
    ctypes.windll.user32.MessageBoxW(None, "Keyboard Hitbox Fixer is already running.",
                                     "Keyboard Hitbox Fixer", 0x40)
    sys.exit(0)

from kbfix.gui import main  # noqa: E402

main()
