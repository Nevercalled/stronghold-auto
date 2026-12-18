import unittest

from growth import project
from replay import replay


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.core = ["伊比利亚", "奥术", "迅捷"]
        self.frame = dict(own=True, round=3, current_layers=dict.fromkeys(self.core, 0))
        self.team = ["深靛", "棘刺", "引星棘刺", "溯光星源"]
        self.rest = dict(deployed=self.team, round=3, phase="rest_end", active=self.core,
                         sources=dict.fromkeys(["深靛", "棘刺", "引星棘刺", "溯光星源"], "精锐"),
                         sale_total=8, spent=12)

    def forecast(self, *windows):
        return project(self.frame, self.core, dict(windows=windows, final_active=self.core, final_deployed=self.team))

    def test_arcane_requires_a_second_deployed_member_at_trigger_and_finish(self):
        core = ["炎", "奥术"]
        frame = dict(own=True, round=3, current_layers={"炎": 10, "奥术": 60}, owned=["卡达"])
        solo = ["年", "拜松", "夕"]
        pair = solo + ["卡达"]
        def score(before, final):
            window = dict(round=3, phase="rest_end", active=core, deployed=before,
                          sources={"夕": "精锐"}, acquired=8)
            return project(frame, core, dict(windows=[window], final_active=core,
                                             final_deployed=final))
        self.assertEqual(score(solo, solo)["layers"], {"炎": 42, "奥术": 0})
        self.assertEqual(score(solo, pair)["layers"]["奥术"], 60)
        self.assertEqual(score(pair, solo)["common"], 0)
        self.assertEqual(score(pair, pair)["layers"]["奥术"], 92)
        self.assertEqual(score(solo + ["夕"], solo + ["夕"])["common"], 0)
        self.assertIsNone(score(["年", "拜松"], pair))
        self.assertIsNone(score(solo, None))

    def test_caps_and_no_global_ceiling(self):
        self.assertEqual(self.forecast(self.rest)["layers"], dict(zip(self.core, [54, 32, 32])))
        self.frame["current_layers"]["伊比利亚"] = 999
        high = dict(self.rest, sale_total=90, spent=90)
        self.assertEqual(self.forecast(high)["layers"], dict(zip(self.core, [1069, 68, 32])))

    def test_missing_or_repeated_window_is_not_evidence(self):
        for windows in ((self.rest, self.rest), (dict(self.rest, round=2),),
                        (dict(self.rest, spent=None),), (dict(self.rest, sources={"旅骨": "普通"}),)):
            self.assertIsNone(self.forecast(*windows))
        self.frame["own"] = False
        self.assertIsNone(self.forecast(self.rest))

    def test_timing_and_effective_layers(self):
        self.core = ["伊比利亚", "聚合"]
        self.frame["current_layers"] = {"伊比利亚": 12, "聚合": 3}
        self.team = ["深靛", "瑰盐", "流明", "蓝毒", "温蒂", "海沫"]
        rest = dict(self.rest, deployed=self.team, sources={"深靛": "普通"}, active=["聚合"])
        battle = dict(deployed=self.team, round=3, phase="battle_end", active=self.core,
                      sources={"流明": "精锐"}, survivors=6)
        defense = dict(battle, phase="defense")
        result = self.forecast(rest, battle, defense)
        self.assertEqual(result["layers"], {"伊比利亚": 24, "聚合": 15})
        self.assertEqual(result["common"], 15)
        self.assertIsNone(self.forecast(dict(battle, phase="rest_end")))
        result = project(self.frame, self.core, dict(windows=[battle], final_active=["聚合"], final_deployed=self.team))
        self.assertEqual(result["common"], 0)

    def test_open_pool_uses_real_increment_and_prefers_survival_under_risk(self):
        core = ["炎", "聚合"]
        owned = ["年", "拜松", "令", "瑰盐", "流明"]
        config = dict(mode="joint", budget_ms=1000, preference="growth",
                      plan=dict(route="open", pool=["风絮", "夕"], initial_owned=owned, core=core))
        def option(name, margin):
            team = owned + ([name] if name else [])
            window = dict(deployed=team, round=3, phase="rest_end", active=core, acquired=15,
                          sources={name: "精锐"} if name else {})
            return dict(legal=True, danger=0, margin=margin, windows=[window], final_active=core, final_deployed=team)
        cards = [dict(name=name, cost=2, forecast=option(name, margin))
                 for name, margin in [("风絮", 4), ("夕", 8)]]
        frame = dict(self.frame, game="growth", page="shop", revision=0, remaining_ms=5000,
                     bench_free=1, owned=owned, gold=5, slots=cards+["empty"]*2,
                     current_layers={"炎": 10, "聚合": 1}, baseline=option(None, 3))
        def last():
            return list(replay(dict(source="synthetic", config=config,
                                    frames=[dict(frame, id=i) for i in (1, 2)])))[-1]
        self.assertEqual(last()["target"], "风絮")
        self.assertEqual(last()["projection"]["common"], 33)
        windows = cards[0]["forecast"]["windows"]
        windows.append(dict(windows[0], round=4))
        self.assertEqual(last()["target"], "夕")
        windows.pop()
        cards[0]["forecast"]["danger"] = 1
        self.assertEqual(last()["target"], "夕")
        cards[0]["forecast"]["danger"] = 0
        for forecast in [frame["baseline"], *(card["forecast"] for card in cards)]:
            forecast["windows"] = []
        self.assertEqual(last()["target"], "夕")
        self.assertEqual(last()["projection"]["common"], 1)

    def test_all_saved_growth_scenarios(self):
        from lineups import rows
        cases = list(rows("growth.csv"))
        self.assertEqual(len(cases), 92)
        for row in cases:
            self.core = row["目标顺序"].split("/")
            self.frame["current_layers"] = dict.fromkeys(self.core, 0)
            n = int(row["取值"])
            if row["组"] == "A":
                names = ["深靛", "棘刺", "引星棘刺", "溯光星源"]
                conditions = dict(sale_total=int(row["变量"].split("总价")[1].split("时")[0]), spent=n)
            elif row["组"] == "B":
                names = ["风絮", "夕", "卡达"]
                conditions = dict(acquired=n)
            else:
                names = ["帕拉斯", "隐德来希", "迷迭香"]
                conditions = dict(front="隐德来希" if n else "empty")
            self.team = row["在场干员"].split("/")
            window = dict(deployed=self.team, round=3, phase="rest_end", sources=dict.fromkeys(names, row["状态"]),
                          active=self.core, **conditions)
            with self.subTest(row=row):
                result = self.forecast(window)
                self.assertEqual(list(result["layers"].values()),
                                 [int(row[f"增量{i}"]) for i in (1, 2, 3)])
