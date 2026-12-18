"""Double-click to start (no console window)."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
sys.stdout = sys.stderr = open(os.path.join(ROOT, "data", "crash.log"), "a", encoding="utf-8")
from kbfix.gui import main  # noqa: E402

main()
