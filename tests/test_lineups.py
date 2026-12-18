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

    def test_locked_route_respects_known_account_and_round_limits(self):
        from lineups import ROUTES
        plan = self.config["plan"]
        for key, value in (("banned", ["流明"]), ("trained", ROUTES["survival"][1:]),
                           ("final_capacity", 7)):
            with self.subTest(key=key):
                plan[key] = value
                with self.assertRaises(ValueError):
                    lock_route(self.config)
                del plan[key]
        plan.update(pool=list(set().union(*ROUTES.values())), banned=["车尔尼"],
                    trained=ROUTES["ranged"], final_capacity=8)
        self.assertEqual(lock_route(self.config)["route"], "ranged")

    def test_unavailable_core(self):
        self.config["plan"]["core"] = ["伊比利亚", "绝技"]
        with self.assertRaises(ValueError):
            self.last()


class BossLineupTest(unittest.TestCase):
    def setUp(self):
        from lineups import ROUTES
        self.team = ROUTES["survival"].copy()
        self.checks = dict(legal=True, frontline=True, healing=True, air=True, wave_clear=True,
                           equipment=True, boss_seconds=45, limit_seconds=60, leaks=0)

    def review(self, outgoing, incoming, *, route="survival", **changes):
        from lineups import review_boss_swap
        return review_boss_swap(route, self.team, [incoming], outgoing, incoming,
                                dict(self.checks, **changes))

    def test_preserve_six_even_when_another_tag_improves(self):
        self.team.remove("旅骨")
        self.team.remove("夜莺")
        self.team.extend(["深靛", "角峰"])
        result = self.review("深靛", "夜莺")
        self.assertEqual(result["lost"]["伊比利亚"], [6])
        self.assertEqual(result["gained"]["聚合"], [3])
        self.assertEqual(result["status"], "hold")

    def test_surplus_seventh_member_can_leave_to_complete_healing_tier(self):
        self.team[self.team.index("夜莺")] = "深靛"
        result = self.review("深靛", "夜莺")
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["lost"], {})
        self.assertEqual(result["gained"], {"聚合": [3]})

    def test_indigo_leaves_only_when_replacement_is_ready(self):
        from lineups import review_boss_swap
        self.team[self.team.index("旅骨")] = "深靛"
        self.assertEqual(self.review("深靛", "旅骨")["status"], "candidate")
        self.assertEqual(review_boss_swap("survival", self.team, [], "深靛", "旅骨",
                                         self.checks)["status"], "hold")
        for condition in (dict(healing=False), dict(frontline=None), dict(air=False),
                          dict(equipment=None), dict(leaks=1), dict(boss_seconds=61),
                          dict(legal=False), dict(wave_clear=False), dict(boss_seconds=None)):
            with self.subTest(condition=condition):
                self.assertNotEqual(self.review("深靛", "旅骨", **condition)["status"], "candidate")

    def test_three_person_breakpoints_and_missing_carry(self):
        from lineups import ROUTES
        self.assertEqual(self.review("夜莺", "角峰")["lost"]["聚合"], [3])
        self.team = ROUTES["ranged"].copy()
        self.assertEqual(self.review("空弦", "角峰", route="ranged")["lost"]["精准"], [3])
        self.assertEqual(self.review("蓝毒", "深靛", route="ranged")["status"], "hold")

    def test_duplicate_or_unrecognized_identity_cannot_complete_team(self):
        self.team[0] = "深靛"
        for unit in ("流明", "未识别"):
            self.team[1] = unit
            self.assertEqual(self.review("深靛", "蓝毒")["status"], "unknown")
