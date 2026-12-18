from pathlib import Path
import unittest

from PIL import Image

from combat import classify_combat, observe_combat
from quick16 import observe


class CombatRecognitionTest(unittest.TestCase):
    def test_blank_never_identifies_stage(self):
        for size, scope in [((1600, 900), "full"), ((1920, 1080), "full"),
                            ((1280, 720), "region")]:
            self.assertEqual(classify_combat(Image.new("L", size), scope), {"page": "unknown"})

    def test_calibrated_and_held_out_battle(self):
        paths = [Path("captures") / f"{n}.png" for n in
                 (1797249607763155900, 1797249625402679600, 1797249498797208500)]
        if not all(path.is_file() for path in paths):
            self.skipTest("local capture cache")
        self.assertEqual([observe(path)["page"] for path in paths], ["battle", "battle", "shop"])

    def test_external_full_and_fragment(self):
        directory = Path("build/research/external")
        paths = [directory / name for name in ("asp3.png", "asp4.jpg", "asp5.jpg",
                                               "asp12.png", "asp13.png")]
        if not all(path.is_file() for path in paths):
            self.skipTest("external image cache")
        self.assertEqual(observe(paths[0]), {"page": "boss"})
        for path in paths[1:3]:
            self.assertEqual(observe(path), {"page": "unknown"})
        for path, label in zip(paths[3:], ["settlement_summary_fragment", "victory_banner_fragment"]):
            self.assertEqual(observe_combat(path, "region"), {"page": "unknown", "evidence": label})
            self.assertEqual(observe(path), {"page": "unknown"})

    def test_phone_battle_hud_and_transitional_frames(self):
        folder = Path("build/live-ready-kaigaku")
        frames = [folder / f"confirm-after-{n}.png" for n in (1, 2, 4, 5)]
        if not all(path.is_file() for path in frames):
            self.skipTest("local 2400x1080 ready-to-battle captures")
        self.assertEqual([observe(path)["page"] for path in frames],
                         ["unknown", "unknown", "battle", "battle"])

    def test_phone_shop_and_dialogs_are_not_battle(self):
        folder = Path("captures")
        frames = [folder / name for name in (
            "1797230153909974000.png", "1797230677968402000.png",
            "1797227288574693000.png")]
        if not all(path.is_file() for path in frames):
            self.skipTest("local 2400x1080 shop and dialog captures")
        self.assertTrue(all(observe_combat(path)["page"] == "unknown" for path in frames))
