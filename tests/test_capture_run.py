import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from capture_run import capture_case, observed_purchase, simulate_delivery
from replay import ROOT, replay


class CapturedPurchaseTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ROOT / "samples/capture-purchase.json").read_text(encoding="utf8"))
        self.folder = ROOT / "captures"
        if not all((self.folder / frame["file"]).exists() for frame in self.manifest["frames"]):
            self.skipTest("local purchase frames")

    def test_recorded_purchase_and_coordinates(self):
        events = list(replay(capture_case(self.manifest, self.folder)))
        self.assertEqual([event["action"] for event in events], ["wait", "select", "confirm", "verified"])
        self.assertEqual(events[-1]["observation"]["gold"], 5)
        with TemporaryDirectory() as temporary:
            db = Path(temporary) / "mock.sqlite"
            result = simulate_delivery(events, db)
            self.assertEqual([item["coordinates"] for item in result["inputs"]], [(863, 750)]*2)
            self.assertIsNone(result["pending"])

    def test_mixed_confirmation_is_rejected(self):
        self.manifest["frames"][2]["file"] = "1797251134162849400.png"
        if not (self.folder / self.manifest["frames"][2]["file"]).exists():
            self.skipTest("local mismatched detail")
        events = list(replay(capture_case(self.manifest, self.folder)))
        self.assertEqual(events[2]["action"], "pause")
        self.assertNotIn("confirm", [event["action"] for event in events])

    def test_duplicate_capture_is_rejected(self):
        self.manifest["frames"][1] = self.manifest["frames"][0]
        with self.assertRaises(ValueError):
            capture_case(self.manifest, self.folder)


    def test_streamed_purchase_uses_only_fresh_evidence(self):
        import subprocess
        import time
        from unittest.mock import Mock
        from execution import InputLedger
        from purchase_run import purchase_once
        case = capture_case(self.manifest, self.folder)
        with TemporaryDirectory() as temporary:
            db = Path(temporary)
            success = InputLedger(db / "success.sqlite")
            send = Mock()
            result = purchase_once(case["frames"], case["config"], success, "fixture",
                                   send, time.monotonic()+10)
            self.assertEqual(result, {"status": "verified", "reason": "paid"})
            self.assertEqual(send.call_count, 2)
            self.assertIsNone(success.pending("fixture"))

            failed = InputLedger(db / "timeout.sqlite")
            send = Mock(side_effect=[None, subprocess.TimeoutExpired("fake", 1)])
            result = purchase_once(case["frames"], case["config"], failed, "fixture",
                                   send, time.monotonic()+10)
            self.assertEqual(result["reason"], "unknown")
            self.assertEqual(send.call_count, 2)
            self.assertEqual(failed.pending("fixture")["action"], "confirm")
            result = purchase_once(case["frames"], case["config"], failed, "fixture",
                                   send, time.monotonic()+10)
            self.assertEqual(result["reason"], "reconciliation_required")
            self.assertEqual(send.call_count, 2)

    def test_recover_payment_requires_two_matching_fresh_frames(self):
        import subprocess
        import time
        from unittest.mock import Mock
        from execution import InputLedger
        from purchase_run import purchase_once, recover_payment
        case = capture_case(self.manifest, self.folder)
        final = case["frames"][-1]
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "recovery.sqlite"
            ledger = InputLedger(path)
            sender = Mock(side_effect=[None, subprocess.TimeoutExpired("fake", 1)])
            result = purchase_once(case["frames"], case["config"], ledger, "fixture",
                                   sender, time.monotonic()+10)
            self.assertEqual(result["reason"], "unknown")
            reopened = InputLedger(path)
            self.assertFalse(recover_payment([final, final], reopened, "fixture"))
            self.assertFalse(recover_payment([final, dict(final, id=5, gold=6)], reopened, "fixture"))
            self.assertFalse(recover_payment([final, dict(final, id=5, revision=2)], reopened, "fixture"))
            self.assertTrue(recover_payment([final, dict(final, id=5)], reopened, "fixture"))
            self.assertIsNone(reopened.pending("fixture"))
            self.assertEqual(sender.call_count, 2)

    def test_deployment_hud_is_evidence_only(self):
        from board_hud import deployment_capacity
        cases = [
            ("1797249531866888200", 8), ("1797249550505814500", 7),
            ("1797249572191967400", 6), ("1797251698383740700", 5),
            ("1797251722942718200", 4), ("1797251903697429000", 3),
            ("1797249541552515300", None), ("1797249607763155900", None),
        ]
        for stamp, count in cases:
            path = self.folder / f"{stamp}.png"
            if not path.exists():
                self.skipTest("local deployment screenshots")
            with self.subTest(stamp=stamp):
                self.assertEqual(deployment_capacity(path), count)
