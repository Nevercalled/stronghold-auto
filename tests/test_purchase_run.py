import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock

from execution import InputLedger
from purchase_run import purchase_once, recover_payment
from replay import ROOT, replay


class PurchaseStreamTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "ledger.sqlite"
        self.ledger = InputLedger(self.path)
        self.send = Mock()
        self.case = json.loads((ROOT / "samples/rounds.json").read_text(encoding="utf8"))
        self.frames = self.case["frames"][3:7]
        self.case["frames"] = self.frames
        self.frames[2]["slot_count"] = 4

    def purchase(self):
        return purchase_once(self.frames, self.case["config"], self.ledger, "fixture",
                             self.send, time.monotonic() + 10)

    def test_conflicting_shop_count_blocks_selection(self):
        self.frames[1]["slot_count"] = 5
        self.assertEqual(self.purchase()["reason"], "purchase_context")
        self.send.assert_not_called()

    def test_changed_layout_never_sends_confirmation(self):
        self.frames[2]["slot_count"] = 5
        self.assertEqual(self.purchase()["reason"], "detail_mismatch")
        self.assertEqual(self.send.call_count, 1)
        self.assertEqual(self.ledger.pending("fixture")["action"], "select")

    def test_missing_layout_blocks_confirmation_in_replay(self):
        del self.frames[2]["slot_count"]
        self.assertEqual([e["action"] for e in replay(self.case)], ["wait", "select", "pause", "wait"])

    def test_five_slots_use_same_position_for_both_taps(self):
        for frame in self.frames:
            if frame["page"] == "shop":
                frame["slots"].append("empty")
            else:
                frame["slot_count"] = 5
        self.assertEqual(self.purchase()["status"], "verified")
        self.assertEqual([call.args[2] for call in self.send.call_args_list], [(458, 750)] * 2)
        self.assertIsNone(self.ledger.pending("fixture"))

    def test_timeout_recovery_requires_fresh_same_context_and_never_resends(self):
        self.send.side_effect = [None, subprocess.TimeoutExpired("simulation", 1)]
        self.assertEqual(self.purchase()["reason"], "unknown")
        self.ledger = InputLedger(self.path)
        self.assertEqual(self.purchase()["reason"], "reconciliation_required")
        first = self.frames[-1]
        second = dict(first, id=first["id"]+1)
        for change in ({"own": False}, {"game": "other"}, {"round": 2}, {"revision": 1},
                       {"gold": 4}, {"slot_count": 5}, {"slots": ["empty"]*5}, {"id": first["id"]},
                       {"page": "battle"}, {"size": (2400, 1080)}, {"layout": "other"}):
            with self.subTest(change=change):
                self.assertFalse(recover_payment([first, dict(second, **change)], self.ledger, "fixture"))
        self.assertTrue(recover_payment([first, second], self.ledger, "fixture"))
        self.assertEqual(self.send.call_count, 2)
        self.assertIsNone(self.ledger.pending("fixture"))

    def test_recorded_delivery_keeps_recoverable_payment_receipt(self):
        from capture_run import simulate_delivery
        db = self.path.with_name("recorded.sqlite")
        events = list(replay(self.case))
        result = simulate_delivery(events[:3], db)
        self.assertEqual([row["coordinates"] for row in result["inputs"]], [(660, 750)] * 2)
        self.assertIsNotNone(result["pending"]["receipt"])
        final = self.frames[-1]
        self.assertTrue(recover_payment([final, dict(final, id=8)], InputLedger(db),
                                        "recorded-captures"))

    def test_context_change_before_selection_prevents_input(self):
        self.frames[1]["size"] = [2400, 1080]
        self.assertEqual(self.purchase()["reason"], "purchase_context")
        self.send.assert_not_called()

    def test_observation_after_battle_cannot_recover_payment(self):
        self.frames = self.frames[:3]
        self.assertEqual(self.purchase()["reason"], "observations_exhausted")
        shop = dict(self.frames[0], id=8, slots=["empty"]*4, gold=3)
        self.assertFalse(recover_payment([dict(shop, id=7, page="battle"), shop, dict(shop, id=9)],
                                         self.ledger, "fixture"))
        self.assertEqual(self.ledger.pending("fixture")["action"], "confirm")

    def test_phone_annotation_replays_but_never_uses_emulator_coordinates(self):
        import csv
        case = json.loads((ROOT / "samples/phone-purchase.json").read_text(encoding="utf8"))
        with (ROOT / "samples/frames.csv").open(encoding="utf8") as manifest:
            labels = {int(row["id"]): row for row in csv.DictReader(manifest)}
        for frame in case["frames"]:
            label = labels[frame["id"]]
            self.assertEqual(frame["file"], label["file"])
            self.assertEqual(frame["gold"], int(label["gold"]))
            self.assertEqual(frame["round"], int(label["round"]))
            self.assertEqual(frame.get("slot_count", len(frame.get("slots", []))), int(label["slots"]))
        events = list(replay(case))
        self.assertEqual([e["action"] for e in events], ["wait", "select", "confirm", "verified"])
        self.assertEqual((events[1]["slot"], events[2]["slot"]), (3, 3))
        self.assertEqual(events[3]["reason"], "paid")
        result = purchase_once(case["frames"], case["config"], self.ledger, "fixture",
                               self.send, time.monotonic()+10)
        self.assertEqual(result["reason"], "purchase_context")
        self.send.assert_not_called()

    def test_recovery_does_not_scan_past_two_inconclusive_frames(self):
        final = self.frames.pop()
        self.assertEqual(self.purchase()["reason"], "observations_exhausted")
        stream = iter([dict(final, id=i, gold=5 if i == 7 else 3) for i in (7, 8, 9)])
        self.assertFalse(recover_payment(stream, self.ledger, "fixture"))
        self.assertEqual(next(stream)["id"], 9)
        self.assertEqual(self.ledger.pending("fixture")["action"], "confirm")

    def test_changed_detail_after_restart_never_pays(self):
        from purchase_run import recover_selection
        detail = dict(self.frames[2], slot_count=5)
        self.frames = self.frames[:2]
        self.assertEqual(self.purchase()["reason"], "observations_exhausted")
        reason = recover_selection([detail], self.case["config"], InputLedger(self.path),
                                   "fixture", self.send, time.monotonic()+10)
        self.assertEqual(reason, "detail_mismatch")
        self.assertEqual(self.ledger.pending("fixture")["action"], "select")
        self.send.assert_called_once()
