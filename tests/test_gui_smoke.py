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
        self.devs, self.hwids, self.assigning, self.last_assigned = [None, None], {}, None, None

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
            w.set_tournament(True)
            self.assertTrue(os.path.exists(gui.CFG))
            w.close()


if __name__ == "__main__":
    unittest.main()
