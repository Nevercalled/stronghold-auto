from copy import deepcopy
import json
import unittest

from replay import ROOT, replay
from shop_advice import shop_advice


class ShopAdviceTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/phone-purchase.json").read_text(encoding="utf8"))
        self.shop, self.stable, self.detail, self.paid = self.case["frames"]

    def run_frames(self, *frames):
        self.case["frames"] = [dict(frame, id=i) for i, frame in enumerate(frames, 1)]
        return list(shop_advice(self.case))

    def test_phone_annotations_match_auto_decisions(self):
        auto = list(replay(self.case))
        advice = list(shop_advice(self.case))
        for automatic, hint in zip(auto, advice, strict=True):
            self.assertEqual((hint["action"], hint["reason"]), (automatic["action"], automatic["reason"]))
            if "slot" in automatic:
                self.assertEqual(hint["slot"], automatic["slot"] + 1)
                self.assertEqual((hint["name"], hint["cost"]), ("镜匠", 2))

    def test_player_can_keep_browsing_and_choose_another_card(self):
        other_detail = dict(self.detail, detail={"slot": 4, "name": "摆渡人", "cost": 2})
        other_purchase = deepcopy(self.shop)
        other_purchase["slots"][4] = "empty"
        other_purchase["gold"] = 3
        hints = self.run_frames(self.shop, self.stable, self.stable, other_detail,
                                other_purchase, other_purchase)
        self.assertEqual([hint["action"] for hint in hints],
                         ["wait", "select", "select", "wait", "wait", "wait"])
        self.assertEqual(hints[-1]["reason"], "no_plan")

    def test_cancelled_confirmation_restarts_shop_observation(self):
        hints = self.run_frames(self.shop, self.stable, self.detail, self.detail, self.shop, self.shop)
        self.assertEqual([hint["action"] for hint in hints],
                         ["wait", "select", "confirm", "confirm", "wait", "select"])

    def test_refresh_and_round_change_replace_old_offer(self):
        refreshed = deepcopy(self.shop)
        refreshed.update(round=3, revision=0)
        refreshed["slots"][3:5] = [refreshed["slots"][4], refreshed["slots"][3]]
        hints = self.run_frames(self.shop, self.stable, refreshed, refreshed)
        self.assertEqual([hint["action"] for hint in hints], ["wait", "select", "wait", "select"])
        self.assertEqual((hints[-1]["name"], hints[-1]["slot"], hints[-1]["round"],
                          hints[-1]["revision"]), ("镜匠", 5, 3, 0))

    def test_lost_context_clears_hint(self):
        for change in (dict(own=None), dict(page="direction"), dict(page="disconnected"),
                       dict(layout="unknown"), dict(remaining_ms=0), dict(slot_count=4)):
            with self.subTest(change=change):
                hints = self.run_frames(self.shop, self.stable, dict(self.stable, **change))
                self.assertEqual(hints[1]["action"], "select")
                self.assertNotIn("slot", hints[-1])

    def test_stale_frame_and_expired_detail_do_not_yield_targets(self):
        self.case["frames"] = [self.shop, self.stable, self.stable,
                               dict(self.detail, remaining_ms=0)]
        hints = list(shop_advice(self.case))
        self.assertEqual(hints[-2]["reason"], "stale_frame")
        self.assertEqual(hints[-1]["reason"], "deadline")
        self.assertTrue(all("slot" not in hint for hint in hints[-2:]))

    def test_battle_with_unknown_layout_closes_preparation(self):
        hints = self.run_frames(self.shop, self.stable, dict(self.stable, page="battle", layout="unknown"),
                                self.shop, self.stable)
        self.assertEqual(hints[-1]["reason"], "preparation_closed")
        self.assertNotIn("slot", hints[-1])
