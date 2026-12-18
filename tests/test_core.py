import unittest
from kbfix.core import FRAME_MS, Stick, is_macro, match_devices

L, R, U, D, P, K, T, KARA = 1, 2, 3, 4, 5, 6, 7, 8
LAYOUT = {L: "left", R: "right", U: "up", D: "down", P: "LP", K: "LK", T: "LP+LK",
          KARA: {"kara": ["MK", "LP+LK"], "frames": 1}}


def press(s, *keys, t=0):
    for k in keys:
        s.key(k, True, t)


class StickTests(unittest.TestCase):
    def test_socd(self):
        s = Stick(LAYOUT)
        press(s, L, t=0); press(s, R, t=5); press(s, D, U, t=6)
        self.assertEqual(s.output(10)[:2], (0, 1))          # neutral x, up wins
        s = Stick(LAYOUT, "last", "neutral")
        press(s, L, t=0); press(s, R, t=5); press(s, D, U, t=6)
        self.assertEqual(s.output(10)[:2], (1, 0))
        s.key(R, False, 11)
        self.assertEqual(s.output(12)[0], -1)                # back to the held one

    def test_combo_key(self):
        s = Stick(LAYOUT)
        press(s, T)
        self.assertEqual(s.output(0)[2], {"LP", "LK"})

    def test_kara_timing(self):
        s = Stick(LAYOUT)
        press(s, KARA, t=100)
        self.assertEqual(s.output(100)[2], {"MK"})
        self.assertAlmostEqual(s.next_due(100), 100 + FRAME_MS)
        self.assertEqual(s.output(100 + FRAME_MS)[2], {"MK", "LP", "LK"})
        self.assertIsNone(s.next_due(100 + FRAME_MS))
        s.key(KARA, False, 140)
        self.assertEqual(s.output(141)[2], frozenset())

    def test_key_repeat_keeps_first_time(self):
        s = Stick(LAYOUT)
        press(s, KARA, t=0); press(s, KARA, t=10)           # Windows auto-repeat
        self.assertEqual(s.output(FRAME_MS)[2], {"MK", "LP", "LK"})
        self.assertEqual(s.most, 1)

    def test_is_macro(self):
        self.assertFalse(is_macro("LP"))
        self.assertFalse(is_macro("left"))
        self.assertTrue(is_macro("LP+LK"))
        self.assertTrue(is_macro(LAYOUT[KARA]))

    def test_tournament_blocks_macros(self):
        s = Stick(LAYOUT, tournament=True)
        press(s, T, KARA, P, L, t=0)
        self.assertTrue(s.handles(T) and s.handles(KARA))      # still hidden from the game
        self.assertEqual(s.output(100), (-1, 0, frozenset({"LP"})))
        self.assertIsNone(s.next_due(0))


class MatchDevicesTests(unittest.TestCase):
    def test_same_slot_wins(self):
        saved = [{"dev": 2, "hwid": "KB"}, {"dev": 3, "hwid": "KB"}]
        self.assertEqual(match_devices(saved, {1: "MAIN", 2: "KB", 3: "KB"}), [2, 3])

    def test_moved_slot_found_by_hwid(self):
        saved = [{"dev": 2, "hwid": "A"}, None]
        self.assertEqual(match_devices(saved, {1: "MAIN", 4: "A"}), [4, None])

    def test_unplugged(self):
        self.assertEqual(match_devices([{"dev": 2, "hwid": "A"}, None], {1: "MAIN"}), [None, None])


if __name__ == "__main__":
    unittest.main()


class HelperTests(unittest.TestCase):
    def test_combo(self):
        from kbfix.core import combo
        self.assertEqual(combo("hp + lk+LP"), "LP+HP+LK")
        self.assertIsNone(combo("LP+XX"))

    def test_keys_for(self):
        from kbfix.core import keys_for
        self.assertEqual(sorted(keys_for({"1": "LP", "2": "HP", "3": "LK", "4": "LP+LK"}, ["LP", "HP", "LK"])),
                         [1, 2, 3])

    def test_poll_estimate(self):
        from kbfix.core import poll_estimate
        self.assertEqual(poll_estimate([0.0, 8.1, 16.0, 8.0, 24.2, 8.05, 0.1, 16.1, 8.0, 32.0]), 125)
        self.assertEqual(poll_estimate([1.0, 2.0, 1.1, 3.0, 1.0, 0.0, 1.05, 2.0, 1.0]), 1000)
        self.assertIsNone(poll_estimate([8.0]))

    def test_frame_of(self):
        from kbfix.core import FRAME_MS, frame_of
        self.assertEqual(frame_of(100 + 2.5 * FRAME_MS, 100), 2)


class HistoryTests(unittest.TestCase):
    def test_rows(self):
        from kbfix.core import history_rows
        ch = [(0.0, (0, -1, frozenset())), (2 * FRAME_MS, (1, -1, frozenset())),
              (3 * FRAME_MS, (1, 0, frozenset({"LP"})))]
        rows = history_rows(ch, 10 * FRAME_MS)
        self.assertEqual(rows, [("→", "LP", 7), ("↘", "", 1), ("↓", "", 2)])
        self.assertEqual(len(history_rows(ch * 10, 0, limit=4)), 4)
