from pathlib import Path
import unittest
from round_one import read


@unittest.skipUnless(Path("captures/1797227748118820000.png").exists(), "local replay")
class RoundOneTest(unittest.TestCase):
    def test_duplicate(self):
        for stamp in (1797226659073664000,1797226890063205000,1797227197556057000):
            state = read(f"captures/{stamp}.png")
            self.assertEqual(state["slots"][2], "ferryman")
            self.assertEqual(state["highlighted_slots"], [3])
        self.assertEqual(read("captures/1797227417787504000.png")["slots"][2], "confirm")

    def test_no_funds(self):
        state = read("captures/1797227748118820000.png")
        self.assertEqual(state["gold"], "0")
        self.assertEqual(state["slots"][1:], ["empty"] * 3)
