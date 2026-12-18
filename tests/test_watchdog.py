"""Runs the real watchdog against a dummy process (no keyboard, no driver, no pad)."""
import subprocess
import sys
import time
import unittest

DUMMY = """
import sys, time
sys.path.insert(0, {root!r})
from kbfix.watchdog import Heartbeat
b = Heartbeat()
mode = sys.argv[1]
for _ in range(5):
    b.tick(); time.sleep(0.05)
if mode == "stop":
    b.stop()
time.sleep(6)                   # 'hang': no more heartbeats
"""


class WatchdogTests(unittest.TestCase):
    def run_case(self, mode):
        import os
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        app = subprocess.Popen([sys.executable, "-c", DUMMY.format(root=root), mode])
        time.sleep(0.15)
        import tempfile
        logf = os.path.join(tempfile.mkdtemp(), "watchdog.log")      # never the real data/logs
        dog = subprocess.Popen([sys.executable, "-c",
                                f"import sys; sys.path.insert(0, {root!r}); from kbfix.watchdog import watch; "
                                f"watch({app.pid}, limit=0.5, log_path={logf!r})"])
        dog.wait(10)
        t = time.monotonic()
        code = app.wait(10) if mode == "hang" else None
        if mode == "stop":
            self.assertIsNone(app.poll())       # left alone
            app.kill()
        return code, time.monotonic() - t

    def test_hang_is_ended(self):
        code, _ = self.run_case("hang")
        self.assertEqual(code, 3)

    def test_clean_stop_is_left_alone(self):
        self.run_case("stop")

    def test_rules(self):
        from kbfix.core import is_panic, stalled
        self.assertTrue(stalled(10.0, 8.0, 1.5))
        self.assertFalse(stalled(10.0, 9.0, 1.5))
        self.assertFalse(stalled(10.0, 0.0, 1.5))
        self.assertFalse(stalled(10.0, -1.0, 1.5))
        self.assertTrue(is_panic(0x77, {0xA2, 0xA4}))
        self.assertFalse(is_panic(0x77, {0xA2}))


if __name__ == "__main__":
    unittest.main()
