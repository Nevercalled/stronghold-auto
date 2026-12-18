import json
import unittest
from copy import deepcopy

from replay import ROOT, replay


class PhaseTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/rounds.json").read_text(encoding="utf8"))
        self.board = self.case["frames"]
        self.shop = deepcopy(self.board[3])

    def play(self, frames):
        self.case["frames"] = [dict(frame, id=i) for i, frame in enumerate(frames, 1)]
        return [(event["action"], event["reason"]) for event in replay(self.case)]

    def test_stale_shop_after_battle(self):
        def page(name, round=1):
            return dict(self.shop, page=name, round=round)
        new_shop = dict(self.shop, round=2)
        result = self.play([self.shop, page("battle"), self.shop, page("defense"),
                            self.shop, page("boss"), self.shop, new_shop, new_shop])
        self.assertEqual(result[2:7:2], [("wait", "preparation_closed")] * 3)
        self.assertEqual(result[-2:], [("wait", "first_frame"), ("select", "affordable")])

    def test_stale_shop_after_ready(self):
        shop = dict(self.shop, slots=["empty"] * 4, ready_allowed=True)
        result = self.play([shop, shop, dict(shop, page="ready"), shop, shop])
        self.assertEqual(result, [("wait", "first_frame"), ("ready", "formation_checked"),
                                  ("verified", "ready"), ("wait", "preparation_closed"),
                                  ("wait", "preparation_closed")])

    def test_switching_round_does_not_verify_ready(self):
        shop = dict(self.shop, slots=["empty"] * 4, ready_allowed=True)
        self.assertEqual(self.play([shop, shop, dict(shop, page="battle", round=2)])[-1],
                         ("pause", "ready_round_changed"))

    def test_report_once_when_payment_interrupted(self):
        result = self.play([self.shop, self.shop, dict(self.shop, page="settlement"),
                            dict(self.shop, page="settlement")])
        self.assertEqual(result[-2:], [("record", "unresolved"), ("wait", "ended")])


    def test_final_evidence_never_fills_unknown_layers(self):
        from settlement import summarize
        frame = {"result": {"outcome": "win", "covenants": {
            "A": {"active": True, "layers": 1050}, "B": {"active": True}}}}
        self.assertIsNone(summarize(frame, ["A", "B"], "settled")["common_layers"])
        frame["result"]["covenants"]["B"] = {"active": True, "layers": 1150}
        self.assertEqual(summarize(frame, ["A", "B"], "settled")["common_layers"], 1050)
        frame["result"]["covenants"]["B"] = {"active": False, "layers": 1150}
        summary = summarize(frame, ["A", "B", "C"], "unresolved")
        self.assertEqual(summary["common_layers"], 0)
        self.assertEqual(summary["outcome"], "unknown")

    def test_transferred_build_preserves_original_three_core_metrics(self):
        from settlement import summarize

        initial_core = ["原甲", "原乙", "原丙"]
        frame = {"result": {"outcome": "win", "covenants": {
            "原甲": {"active": True, "layers": 1200},
            "原乙": {"active": False, "layers": 999},
            "新核心": {"active": True, "layers": 1600},
        }}}
        summary = summarize(frame, initial_core, "settled")
        self.assertEqual(summary["effective_layers"], {"原甲": 1200, "原乙": 0, "原丙": None})
        self.assertEqual(summary["common_layers"], 0)

    def test_stale_settlement_after_new_round(self):
        result = self.play([dict(self.shop, page="battle"), dict(self.shop, round=2),
                            dict(self.shop, page="settlement")])
        self.assertEqual(result[-1], ("pause", "old_round"))

    def test_recognized_phone_battle_prevents_reopening_the_same_shop(self):
        from quick16 import observe

        battle = ROOT / "build/live-ready-kaigaku/confirm-after-4.png"
        if not battle.is_file():
            self.skipTest("local 2400x1080 battle frame")
        self.assertEqual(observe(battle)["page"], "battle")
        result = self.play([self.shop, dict(self.shop, page=observe(battle)["page"]),
                            self.shop, self.shop])
        self.assertEqual(result[-2:], [("wait", "preparation_closed")] * 2)

    def test_phone_round_two_requires_new_shop_evidence(self):
        from device_preview import inspect_png

        folders = ROOT / "build"
        round_one_shop = ROOT / "captures/1797401531591656000.png"
        battle_frame = folders / "live-ready-kaigaku/confirm-after-4.png"
        new_shop_frames = [folders / f"live-round-two-transition/{n:04d}.png" for n in (1, 2)]
        if not all(path.is_file() for path in [round_one_shop, battle_frame, *new_shop_frames]):
            self.skipTest("local phone cross-round capture sequence")
        observed = [inspect_png(path.read_bytes())
                    for path in [round_one_shop, battle_frame, *new_shop_frames]]
        self.assertEqual([frame["page"] for frame in observed], ["shop", "battle", "shop", "shop"])
        self.assertEqual([frame["purchase"].get("gold") for frame in observed[2:]], ["7", "7"])

        # Round and offers come from the reviewed shop screenshots. Revision and time are replay inputs.
        old = dict(self.shop, round=1, gold=4,
                   slots=[{"name": "盟约之币", "cost": 1}, {"name": "褐果", "cost": 2},
                          {"name": "摆渡人", "cost": 2}, "empty"])
        battle = dict(old, page=observed[1]["page"])
        new = dict(old, round=2, gold=7,
                   slots=[{"name": "坚守盾牌", "cost": 1}, {"name": "镜匠", "cost": 2},
                          {"name": "褐果", "cost": 2}, {"name": "慕斯", "cost": 2}])
        self.case["config"]["targets"] = ["镜匠", "褐果"]
        self.assertEqual(self.play([old, battle, old, new, new]),
                         [("wait", "first_frame"), ("wait", "battle"),
                          ("wait", "preparation_closed"), ("wait", "first_frame"),
                          ("select", "affordable")])
        self.assertEqual(self.play([old, battle, new, old])[-1], ("pause", "old_round"))
