"""presses.py 的測試：抖動只能加料，不能改變「真正按了幾次」。"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import presses  # noqa: E402

DEBOUNCE_MS = 5  # app/debounce.h 的 DEBOUNCE_SAMPLES，每次隔 1 ms


class Pulses(unittest.TestCase):
    P = presses.schedule(1, 300)

    def test_without_bounce_pulses_are_the_presses(self):
        self.assertEqual(presses.pulses(self.P, 1, bounce=False), self.P)

    def test_pulses_are_sorted_and_never_touch(self):
        q = presses.pulses(self.P, 1, bounce=True)
        self.assertTrue(all(a < b for a, b in q))
        self.assertTrue(all(b < c for (_, b), (c, _) in zip(q, q[1:])))

    def test_bounce_really_adds_edges_and_repeats_with_the_seed(self):
        q = presses.pulses(self.P, 1, bounce=True)
        self.assertGreater(len(q), 2 * len(self.P))
        self.assertEqual(q, presses.pulses(self.P, 1, bounce=True))
        self.assertNotEqual(q, presses.pulses(self.P, 2, bounce=True))

    def test_every_press_has_exactly_one_solid_part(self):
        # 夠長、去彈跳該認的脈波：一次按鍵剛好一段，而且落在那次按鍵裡面
        solid = [p for p in presses.pulses(self.P, 1, bounce=True) if p[1] - p[0] >= DEBOUNCE_MS]
        self.assertEqual(len(solid), len(self.P))
        for (a, b), (s, e) in zip(self.P, solid):
            self.assertTrue(a <= s and e == b, ((a, b), (s, e)))
            self.assertGreater(b, s + DEBOUNCE_MS)  # 認出來的時候還按著

    def test_some_noise_is_far_from_any_press(self):
        far = [q for q in presses.pulses(self.P, 1, bounce=True)
               if all(q[1] + 20 < a or q[0] > b + 20 for a, b in self.P)]
        self.assertGreater(len(far), 10)
        self.assertTrue(all(b - a < DEBOUNCE_MS for a, b in far))


class Hold(unittest.TestCase):
    def test_one_press_that_never_ends(self):
        # ESP32-C3 的 QEMU 讀腳位永遠是 0，等於從開機起一直按著。STM32 要能照做才能比
        (a, b), = presses.hold(0)
        self.assertEqual(a, 0)
        self.assertGreater(b, 24 * 3600 * 1000)
        self.assertLess(b, 2**32)  # 放進記憶體的是 32 位元


class Edges(unittest.TestCase):
    def test_press_is_low_and_release_is_high(self):
        us = presses.EDGE_OFFSET_US
        self.assertEqual(presses.edges([(100, 120), (300, 301)]),
                         [(100000 + us, 0), (120000 + us, 1), (300000 + us, 0), (301000 + us, 1)])


if __name__ == "__main__":
    unittest.main()
