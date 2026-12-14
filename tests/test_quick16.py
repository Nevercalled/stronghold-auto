import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from quick16 import observe


class QuickReplay(unittest.TestCase):
    def test_blank(self):
        with TemporaryDirectory() as folder:
            for size in ((1600, 900), (2400, 1080)):
                path = Path(folder) / "blank.png"
                Image.new("RGB", size).save(path)
                self.assertEqual(observe(path), {"page": "unknown"})

    def test_first_round(self):
        stamps = [
            1797249498797208500, 1797249507648090100, 1797249517126684200,
            1797249524923798400, 1797249531866888200, 1797249585093841900,
            1797249594861966900,
        ]
        paths = [Path("captures") / f"{s}.png" for s in stamps]
        if not all(p.exists() for p in paths):
            self.skipTest("local MuMu replay")
        states = [observe(p) for p in paths]
        for i, name, slot in [(0, "角峰", 1), (2, "灰喉", 3), (4, "角峰", 2)]:
            before, detail, after = states[i:i+3]
            self.assertEqual(detail, {"page": "detail"})
            self.assertEqual(before["slots"][slot], name)
            self.assertEqual(after["slots"][slot], "empty")
            self.assertEqual(int(before["gold"]) - int(after["gold"]), 2)

    def test_second_round_and_upgrade(self):
        stamps = [1797250914738342600, 1797251131741832600, 1797251330581932100,
                  1797251519891896900, 1797251766070926000, 1797251820232221900,
                  1797251831303838400, 1797251840795633500, 1797251851447673800]
        paths = [Path("captures") / f"{s}.png" for s in stamps]
        if not all(p.exists() for p in paths):
            self.skipTest("local MuMu second round")
        states = [observe(p) for p in paths]
        for i, gold in enumerate("7531"):
            self.assertEqual(states[i], {"page": "shop", "round": "2", "gold": gold,
                "slots": ["coin"] + ["empty"]*i + ["夏栎", "拜松", "镜匠"][i:]})
        self.assertEqual([s["page"] for s in states[4:]],
                         ["ready_warning", "upgrade", "shop", "coin_detail", "shop"])
        self.assertEqual(states[6]["slots"], ["empty", "coin"] + ["empty"]*3)
        self.assertEqual(states[8]["slots"], ["empty"]*5)
        self.assertEqual(states[8]["gold"], "0")

    def test_highlighted_shop(self):
        paths = sorted(Path("captures").glob("179725198*.png"))
        if not paths:
            self.skipTest("local MuMu third round")
        for path in paths:
            self.assertEqual(observe(path), {"page": "shop", "round": "3", "gold": "8",
                "slots": ["简易通讯机", "奥斯塔", "波登可", "角峰", "夏栎"]})

    def test_stability(self):
        from unittest.mock import patch
        from quick16 import stable_shop
        shop = {"page": "shop", "round": "3", "gold": "8", "slots": ["coin"]*5}
        with patch("quick16.observe", side_effect=[shop, {"page": "detail"}, shop]):
            self.assertEqual(stable_shop("abc"), {"page": "unknown"})
        with patch("quick16.observe", return_value=shop):
            self.assertEqual(stable_shop("ab"), shop)
            with self.assertRaises(ValueError):
                stable_shop("aa")
        with patch("quick16.observe", return_value=dict(shop, gold="unknown")):
            self.assertEqual(stable_shop("ab"), {"page": "unknown"})
