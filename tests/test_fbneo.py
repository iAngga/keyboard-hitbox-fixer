import os
import tempfile
import unittest

from kbfix import fbneo

INI = '''version 0x029744
input  "P1 Coin"          switch 0x0E
input  "P1 Strong Kick"   switch 0x33
input  "P2 Up"            switch 0x4102
input  "Reset"            switch 0x3D
macro  "P1 3x Kick"       switch 0x34
macro  "System Pause"     undefined
'''


class FbneoTests(unittest.TestCase):
    def test_remap_p1_only(self):
        out = fbneo.remap(INI, {1: 0, 2: None})
        self.assertIn('"P1 Coin"          switch 0x4086', out)
        self.assertIn('"P1 Strong Kick"   switch 0x4004', out)
        self.assertIn('"P1 3x Kick"       switch 0x4005', out)
        self.assertIn('"P2 Up"            switch 0x4102', out)      # left as it is
        self.assertIn('"Reset"            switch 0x3D', out)

    def test_apply_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            path = fbneo.ini_path(d)
            with open(path, "w", encoding="utf-8") as f:
                f.write(INI)
            fbneo.apply({1: 1, 2: 0}, d)
            fbneo.apply({1: 0, 2: 1}, d)                    # the backup keeps the first original
            with open(path, encoding="utf-8") as f:
                self.assertIn('"P2 Up"            switch 0x4102', f.read())
            self.assertTrue(fbneo.restore(d))
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), INI)


if __name__ == "__main__":
    unittest.main()
