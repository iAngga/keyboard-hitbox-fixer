"""Builds the window with a fake fixer: no hook, no driver, no virtual pad, no real config."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


class FakeFixer:
    def __init__(self, cfg, on_change=None):
        from kbfix.winio import Pad, make_stick
        self.cfg = cfg
        n = 2 if cfg.get("mode") == "multi" else 1
        self.pads = [Pad(make_stick(cfg, k)) for k in ("layout", "p2_layout")[:n]]
        self.enabled, self.raw, self.raw_most = True, set(), 0
        import threading
        from collections import deque
        self.lock = threading.RLock()
        self.t0, self.lat, self.gaps, self.events = 0, deque([0.1, 0.3]), deque(), deque([(20.0, 0, 0x4A, True)])
        self.devs, self.hwids, self.assigning, self.last_assigned = [None, None], {}, None, None

    @staticmethod
    def now(): return 100.0

    def start(self): pass
    def stop(self): pass
    def reconfigure(self, cfg): self.cfg = cfg
    def toggle(self): self.enabled = not self.enabled
    def unassign(self, i): self.devs[i] = None


class GuiSmoke(unittest.TestCase):
    def test_window_both_modes(self):
        from PySide6.QtWidgets import QApplication
        from kbfix import gui
        app = QApplication.instance() or QApplication([])  # noqa: F841
        with tempfile.TemporaryDirectory() as d:
            gui.CFG = os.path.join(d, "config.json")
            w = gui.Main(fixer_cls=FakeFixer)
            self.assertFalse(w.multi())
            w.set_mode(1)
            self.assertTrue(w.multi())
            self.assertEqual(len(w.fx.pads), 2)
            w.who.setCurrentIndex(1)
            w.default_layout()
            w.start_assign(0)
            w.refresh()
            self.assertIn("Press any key", w.kb_label[0].text())
            w.show_latency()
            self.assertIn("median", w.lat_note.text())
            w.chord.setCurrentText("HP+LK+LP")
            w.fx.pads[0].stick.key(0x4C, True, 0)        # L = HP held, N and J missing
            w.show_chord()
            self.assertIn("not sending", w.chord_note.text())
            w.combo_for_chord()
            w.fx.raw.add(0x51)                             # Q
            w.refresh()
            self.assertEqual(w.cfg["layout"]["81"], "LP+HP+LK")
            w.set_view(1, 1)                               # P2's own view changes, not P1's history
            self.assertEqual(w.views[1].style, "Keyboard")
            w.set_view(1, 0)
            self.assertEqual(w.views[1].style, "Hitbox")
            self.assertEqual(w.views[0].style, "Keyboard")
            w.game.setCurrentText("Street Fighter V")
            w.game_layout()
            self.assertEqual(w.cfg["p2_layout"]["186"], "MP+MK")
            self.assertIn("V-Trigger", w.game_note.text())
            w.pad_type.setCurrentText("DualShock 4")
            self.assertEqual(w.cfg["pad_type"], "DualShock 4")
            w.show_slots()
            self.assertIn("P1", w.slot_note.text())
            w.ov_check.setChecked(True)
            self.assertTrue(w.overlay.isVisible())
            w.set_mode(0)                                  # rebuilds the overlay for one player
            w.refresh()
            w.set_tournament(True)
            self.assertTrue(os.path.exists(gui.CFG))
            w.close()


if __name__ == "__main__":
    unittest.main()
