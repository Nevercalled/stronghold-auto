from dataclasses import replace
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock

from execution import InputLedger
from round_run import run_round
from simulate_round import fixture_frames, simulate

ROOT = Path(__file__).resolve().parents[1]


class RoundExecutionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((ROOT / "samples/round-execution.json").read_text(encoding="utf8"))
        self.folder = ROOT / "captures"
        if not all((self.folder / row["file"]).is_file() for row in self.fixture["frames"]):
            self.skipTest("local first-round captures")
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "round.sqlite"

    def run_fixture(self, frames, send, ledger):
        return run_round(frames, self.fixture["plan"], self.fixture["config"], ledger,
                         "fake", send, time.monotonic()+20)

    def test_full_round(self):
        result = simulate(self.fixture, self.folder, self.db)
        self.assertEqual(result["status"], "verified")
        self.assertEqual([step["action"] for step in result["steps"]],
                         ["purchase", "purchase", "deploy", "deploy", "purchase", "ready"])
        self.assertEqual(len(result["commands"]), 11)
        self.assertIsNone(result["pending"])
        self.assertTrue(result["synthetic_frames"])

    def test_wrong_cell_blocks_later_steps(self):
        frames = list(fixture_frames(self.fixture, self.folder))
        wrong = frames[9]
        frames[9] = replace(wrong, board=replace(wrong.board, board={
            **wrong.board.board, "cell": "r3c1"}))
        sender = Mock()
        ledger = InputLedger(self.db)
        result = self.run_fixture(frames, sender, ledger)
        self.assertEqual(result["reason"], "wrong_target")
        self.assertEqual(sender.call_count, 5)
        self.assertEqual(ledger.pending("fake")["action"], "deployment_drag")

    def test_timeout_blocks_subsequent_run(self):
        sender = Mock(side_effect=[None, subprocess.TimeoutExpired("fake", 1)])
        ledger = InputLedger(self.db)
        result = self.run_fixture(fixture_frames(self.fixture, self.folder), sender, ledger)
        self.assertEqual(result["reason"], "unknown")
        result = self.run_fixture(fixture_frames(self.fixture, self.folder), sender,
                                  InputLedger(self.db))
        self.assertEqual(result["reason"], "reconciliation_required")
        self.assertEqual(sender.call_count, 2)

    def test_changed_round_blocks_input(self):
        frames = list(fixture_frames(self.fixture, self.folder))
        select = frames[1]
        frames[1] = replace(select, board=replace(select.board,
                            scene=replace(select.board.scene, round=2)))
        sender = Mock()
        result = self.run_fixture(frames, sender, InputLedger(self.db))
        self.assertEqual(result["status"], "paused")
        sender.assert_not_called()
