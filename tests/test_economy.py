from copy import deepcopy
import json
import unittest

from replay import ROOT, replay


class EconomyTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/strategy.json").read_text(encoding="utf8"))
        self.case["config"]["preference"] = "clear"
        for frame in self.case["frames"]:
            frame.update(level=2, frozen=False, refresh_budget=2, future_shop=True)
            frame["economy"] = {
                action: dict(cost=price, duration_ms=600, legal=True, danger=0, margin=margin,
                             layers={"伊比利亚": 4, "聚合": 4})
                for action, price, margin in [("refresh", 1, 9), ("freeze", 0, 10), ("upgrade", 5, 11)]
            }

    def actions(self):
        return [e["action"] for e in replay(self.case)]

    def choose(self, action):
        for frame in self.case["frames"]:
            frame["economy"] = {action: frame["economy"][action]}

    def after(self, **changes):
        frame = deepcopy(self.case["frames"][-1])
        frame.update(id=frame["id"]+1, **changes)
        self.case["frames"].append(frame)

    def test_upgrade_requires_price_level_and_new_revision(self):
        self.after(level=3, gold=2, revision=2, slots=["empty"]*5)
        self.assertEqual(self.actions(), ["wait", "upgrade", "verified"])
        for change in (dict(level=2), dict(gold=3), dict(revision=1), dict(own=False),
                       dict(round=4), dict(page="battle")):
            with self.subTest(change=change):
                original = self.case["frames"][-1]
                self.case["frames"][-1] = dict(original, **change)
                self.assertNotEqual(self.actions()[-1], "verified")
                self.case["frames"][-1] = original

    def test_freeze_when_upgrade_breaks_reserve(self):
        self.case["config"]["reserve"] = 3
        self.after(frozen=True)
        self.assertEqual(self.actions(), ["wait", "freeze", "verified"])
        self.case["frames"][-1]["slots"][0] = "empty"
        self.assertNotEqual(self.actions()[-1], "verified")

    def test_same_cards_can_confirm_refresh_without_repeating(self):
        self.choose("refresh")
        self.after()
        self.after(gold=6, revision=2)
        self.assertEqual(self.actions(), ["wait", "refresh", "wait", "verified"])

    def test_no_refresh_when_budget_time_or_evidence_missing(self):
        self.choose("refresh")
        for change in (dict(refresh_budget=0), dict(frozen=True), dict(remaining_ms=1300)):
            case = deepcopy(self.case)
            for frame in case["frames"]:
                frame.update(change)
            self.assertEqual(list(replay(case))[-1]["action"], "select")
        for change in (dict(cost=None), dict(legal=False), dict(danger=1), dict(duration_ms=None)):
            case = deepcopy(self.case)
            for frame in case["frames"]:
                frame["economy"]["refresh"].update(change)
            self.assertEqual(list(replay(case))[-1]["action"], "select")

    def test_extra_commitment_blocks_otherwise_affordable_purchase(self):
        for frame in self.case["frames"]:
            frame.pop("economy")
            frame["slots"][0]["forecast"]["extra_cost"] = 3
        result = list(replay(self.case))[-1]
        self.assertEqual(result["target"], "瑰盐")

    def test_no_freeze_without_next_shop_or_with_changed_quote(self):
        self.choose("freeze")
        self.case["frames"][-1]["economy"]["freeze"]["cost"] = 1
        self.assertEqual(self.actions()[-1], "wait")
        for frame in self.case["frames"]:
            frame["future_shop"] = False
            frame["economy"]["freeze"]["cost"] = 0
        self.assertEqual(self.actions()[-1], "select")

    def test_round_budget_survives_resampling_and_resets_next_round(self):
        self.choose("refresh")
        for frame in self.case["frames"]:
            frame["refresh_budget"] = 1
            frame["bench_free"] = 0
        self.after(gold=6, revision=2)
        self.after()
        self.after()
        self.after(round=4, revision=0)
        self.after()
        self.assertEqual(self.actions(), ["wait", "refresh", "verified", "wait", "wait", "wait", "refresh"])

    def test_unreadable_post_upgrade_cannot_verify(self):
        self.after(gold=2, level=3, revision=2, slots=[])
        self.assertEqual(self.actions()[-1], "wait")

    def test_price_is_not_a_prediction(self):
        for frame in self.case["frames"]:
            frame["economy"] = {"refresh": dict(legal=True, cost=1, duration_ms=500)}
        self.assertEqual(self.actions()[-1], "select")

    def test_incomplete_baseline_blocks_comparison(self):
        for frame in self.case["frames"]:
            del frame["baseline"]["layers"]["聚合"]
        self.assertEqual(self.actions(), ["wait", "wait"])

    def test_replay_never_upgrades_using_a_stale_shop(self):
        self.after(gold=2, level=3, revision=2, slots=["empty"]*5)
        self.after()
        self.assertEqual(self.actions(), ["wait", "upgrade", "verified", "wait"])
