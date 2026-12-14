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
