import json
import unittest
from lineups import catalog, membership, route_report, lock_route
from replay import ROOT, replay


class StrategyTest(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/strategy.json").read_text(encoding="utf8"))
        self.config = self.case["config"]
        self.current = self.case["frames"][-1]

    def last(self):
        return list(replay(self.case))[-1]

    def test_catalog(self):
        thresholds, traits = catalog()
        self.assertEqual(len(thresholds), 26)
        self.assertEqual(len(traits), 444)
        self.assertEqual(membership(["角峰", "角峰"])["坚守"]["count"], 1)
        for route in ("joint", "survival", "ranged"):
            report = route_report(route, [])
            self.assertEqual(report["native"]["伊比利亚"]["count"], 6)
            self.assertNotIn("深靛", report["missing"])

    def test_same_shop(self):
        self.assertEqual(lock_route(self.config)["route"], "survival")
        for pref, name in [("clear", "蓝毒"), ("balanced", "瑰盐"), ("growth", "海沫")]:
            self.current["preference"] = pref
            self.assertEqual(self.last()["target"], name)
        self.config["reserve"] = 4
        self.assertEqual(self.last()["target"], "瑰盐")
        self.config["reserve"] = 6
        self.assertEqual(self.last()["action"], "wait")

    def test_hard_constraints(self):
        self.current["slots"][0]["forecast"]["danger"] = 1
        self.assertEqual(self.last()["target"], "瑰盐")
        self.current["owned"].append("瑰盐")
        self.assertEqual(self.last()["target"], "海沫")
        self.current["slots"][2]["forecast"]["legal"] = False
        self.assertEqual(self.last()["action"], "wait")
        self.current["bench_free"] = 0
        self.assertEqual(self.last()["action"], "wait")

    def test_hold_and_capacity(self):
        self.current["baseline"]["margin"] = 10
        self.assertEqual(self.last()["action"], "wait")
        self.current["baseline"]["margin"] = 0
        self.current["bench_free"] = 0
        self.assertEqual(self.last()["action"], "wait")

    def test_unavailable_core(self):
        self.config["plan"]["core"] = ["伊比利亚", "绝技"]
        with self.assertRaises(ValueError):
            self.last()
