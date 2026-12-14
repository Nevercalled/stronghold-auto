import json
import unittest
from replay import ROOT, replay


class IntegratedReplayTest(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/integrated.json").read_text(encoding="utf8"))
        self.frames = self.case["frames"]

    def decisions(self):
        return [(e["action"], e["reason"]) for e in replay(self.case)]

    def test_full_round(self):
        decisions = self.decisions()
        meaningful = [(a, r) for a, r in decisions if a != "wait"]
        self.assertEqual([a for a, _ in meaningful], [
            "select", "confirm", "verified", "deploy", "verified", "swap", "verified",
            "promote", "verified", "ready", "verified", "record",
        ])

    def test_payment_is_exclusive(self):
        self.frames[3]["gold"] = 6
        for frame in self.frames[4:6]:
            frame["gold"] = 6
        self.assertEqual(self.decisions()[3:6], [
            ("wait", "resample"), ("wait", "resample"), ("pause", "unverified"),
        ])

    def test_changed_offer_stops(self):
        self.frames[2]["revision"] += 1
        self.assertEqual(self.decisions()[2], ("pause", "shop_changed"))

    def test_interruption_never_retries_input(self):
        for index in (3, 6, 16):
            with self.subTest(index=index):
                frame = self.frames[index]
                previous = frame["page"]
                frame["page"] = "disconnected"
                decisions = self.decisions()
                self.assertEqual(decisions[index], ("pause", "disconnected"))
                self.assertTrue(all(a == "wait" for a, _ in decisions[index+1:]))
                frame["page"] = previous


    def test_unreadable_shop_does_not_dispatch(self):
        self.frames[1]["slots"] = [None] * 4
        decisions = self.decisions()
        self.assertEqual(decisions[1], ("wait", "incomplete_slot"))
        self.assertEqual(decisions[2], ("pause", "orphan_dialog"))

    def test_board_action_owns_frames_even_when_stock_returns(self):
        for frame in self.frames[6:8]:
            frame["slots"][0] = {"name": "新人", "cost": 2}
        decisions = self.decisions()
        self.assertEqual(decisions[6], ("verified", "formation_verified"))
        self.assertEqual(decisions[7][0], "wait")
