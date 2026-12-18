from dataclasses import replace
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from execution import Input, InputLedger, Scene, adb_sender


class ExecutionTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "actions.sqlite"
        self.ledger = InputLedger(self.path)
        self.scene = Scene("game", 10, 1, "shop", "layout", (1600, 900), True)
        self.action = Input(self.scene, "select", "tap", (600, 745), time.monotonic()+20)

    def test_delivery_requires_separate_verification(self):
        send = Mock()
        self.assertEqual(self.ledger.dispatch("device", self.action, self.scene, send), "sent")
        self.assertEqual(self.ledger.pending("device")["status"], "sent")
        with self.assertRaises(RuntimeError):
            self.ledger.dispatch("device", self.action, self.scene, send)
        view = replace(self.scene, page="detail", frame=11)
        self.assertFalse(self.ledger.reconcile("device", 10, view, "paid"))
        self.assertFalse(self.ledger.reconcile("device", 10, replace(view, own=False), "same_offer"))
        self.assertTrue(self.ledger.reconcile("device", 10, view, "same_offer"))
        self.assertIsNone(self.ledger.pending("device"))
        confirm = Input(view, "confirm", "tap", (600, 745), time.monotonic()+20)
        self.assertEqual(self.ledger.dispatch("device", confirm, view, send), "sent")
        self.assertEqual(send.call_count, 2)

    def test_timeout_survives_reopen(self):
        send = Mock(side_effect=subprocess.TimeoutExpired("adb", 5))
        self.assertEqual(self.ledger.dispatch("device", self.action, self.scene, send), "unknown")
        reopened = InputLedger(self.path)
        self.assertEqual(reopened.pending("device")["error"], "TimeoutExpired")
        other = replace(self.scene, game="another", frame=11)
        with self.assertRaises(RuntimeError):
            reopened.dispatch("device", replace(self.action, scene=other), other, send)
        self.assertEqual(send.call_count, 1)

    def test_crash_after_journaling(self):
        send = Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            self.ledger.dispatch("device", self.action, self.scene, send)
        reopened = InputLedger(self.path)
        self.assertEqual(reopened.pending("device")["status"], "started")
        view = replace(self.scene, page="detail", frame=11)
        self.assertFalse(reopened.reconcile("device", 10, view, "same_offer"))
        self.assertTrue(reopened.reconcile("device", 10, view, "same_offer", sender_stopped=True))

    def test_stale_outside_and_failed_journal(self):
        send = Mock()
        for action, scene in [
            (self.action, replace(self.scene, frame=11)),
            (replace(self.action, expires_at=0), self.scene),
            (replace(self.action, args=(1600, 100)), self.scene),
        ]:
            with self.assertRaises(ValueError):
                self.ledger.dispatch("device", action, scene, send)
        with patch.object(self.ledger, "_connect", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                self.ledger.dispatch("device", self.action, self.scene, send)
        send.assert_not_called()

    @patch("execution.subprocess.run")
    def test_adb_transport(self, run):
        adb_sender("adb")("emulator-5554", "swipe", (1, 2, 3, 4, 350))
        run.assert_called_once_with(
            ["adb", "-s", "emulator-5554", "shell", "input", "swipe", "1", "2", "3", "4", "350"],
            check=True, timeout=5)


    def test_integrated_replay_uses_one_input_at_a_time(self):
        import json
        from replay import ROOT, replay
        case = json.loads((ROOT / "samples/integrated.json").read_text(encoding="utf8"))
        send = Mock()
        verified = 0
        for event in replay(case):
            frame = event["observation"]
            scene = Scene(frame["game"], frame["id"], frame["round"], frame["page"],
                          "synthetic", (1600, 900), frame["own"])
            action, reason = event["action"], event["reason"]
            previous = self.ledger.pending("device")
            if previous and action in ("confirm", "verified"):
                self.assertTrue(self.ledger.reconcile("device", previous["frame"], scene, reason))
                verified += 1
            if action in ("select", "confirm", "deploy", "swap", "promote", "ready"):
                click = action in ("select", "confirm", "promote", "ready")
                gesture, coords = ("tap", (10, 20)) if click else ("swipe", (1, 2, 3, 4, 350))
                command = Input(scene, action, gesture, coords, time.monotonic()+20)
                self.assertEqual(self.ledger.dispatch("device", command, scene, send), "sent")
        self.assertEqual(send.call_count, 6)
        self.assertEqual(verified, 6)
        self.assertIsNone(self.ledger.pending("device"))

    def test_failed_next_record_rolls_back_previous_verification(self):
        send = Mock()
        self.ledger.dispatch("device", self.action, self.scene, send)
        view = replace(self.scene, page="detail", frame=11)
        command = replace(self.action, scene=view, action="confirm")
        with self.assertRaises(TypeError):
            self.ledger.dispatch("device", command, view, send, follows=10, receipt=object())
        self.assertEqual(InputLedger(self.path).pending("device")["action"], "select")
        send.assert_called_once()
