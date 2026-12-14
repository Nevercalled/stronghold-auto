import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock

from execution import InputLedger
from match_run import run_match
from simulate_match import match_frames, simulate

ROOT = Path(__file__).resolve().parents[1]


class MatchExecutionTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((ROOT / "samples/match-execution.json").read_text(encoding="utf8"))
        self.folder = ROOT / "captures"
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "match.sqlite"
        self.sender = Mock()
        self.fixture["frames"] = [f for f in self.fixture["frames"] if f["round"] > 1]
        del self.fixture["plans"]["1"]

    def run_synthetic(self, mode="joint"):
        self.fixture["config"]["mode"] = mode
        plans = {int(number): plan for number, plan in self.fixture["plans"].items()}
        return run_match(match_frames(self.fixture, self.folder), plans,
                         self.fixture["config"], InputLedger(self.db), "fake", self.sender,
                         time.monotonic()+10, core=self.fixture["core"])

    def test_joint_extra_round_and_one_settlement(self):
        result = self.run_synthetic()
        self.assertEqual(result["status"], "finished")
        self.assertEqual([entry["round"] for entry in result["rounds"]], [2, 3, 4, 5, 6])
        self.assertEqual(result["settlement"]["common_layers"], 999)
        self.assertEqual(result["phases"].count({"page": "settlement", "round": 6}), 1)
        self.assertEqual(self.sender.call_count, 5)
        self.assertIn("ignored_closed_round_shop", result["warnings"])

    def test_solo_never_follows_joint_defense(self):
        result = self.run_synthetic("solo")
        self.assertEqual(result["reason"], "defense_in_solo")
        self.assertEqual(self.sender.call_count, 2)

    def test_missing_battle_does_not_open_next_round(self):
        self.fixture["frames"] = [f for f in self.fixture["frames"]
                                  if (f["round"], f["page"]) != (2, "battle")]
        result = self.run_synthetic()
        self.assertEqual(result["reason"], "missing_battle_transition")
        self.assertEqual(self.sender.call_count, 1)

    def test_disconnect_keeps_ready_pending(self):
        self.fixture["frames"][2]["page"] = "disconnected"
        result = self.run_synthetic()
        self.assertEqual(result["reason"], "disconnected")
        self.assertEqual(result["pending"]["action"], "ready")
        self.assertEqual(self.sender.call_count, 1)

    def test_spectating_never_clicks_ready(self):
        for frame in self.fixture["frames"]:
            frame["own"] = False
        result = self.run_synthetic()
        self.assertEqual(result["reason"], "settlement_ownership")
        self.sender.assert_not_called()

    def test_unplanned_shop_stops(self):
        del self.fixture["plans"]["3"]
        result = self.run_synthetic()
        self.assertEqual(result["reason"], "round_plan_missing")
        self.assertEqual(self.sender.call_count, 1)

    def test_from_first_round(self):
        first = json.loads((ROOT / "samples/round-execution.json").read_text(encoding="utf8"))
        if not all((self.folder / frame["file"]).is_file() for frame in first["frames"]):
            self.skipTest("local first-round captures")
        result = simulate(self.fixture, self.folder, self.db, first)
        self.assertEqual(result["status"], "finished")
        self.assertEqual([entry["round"] for entry in result["rounds"]], list(range(1, 7)))
        self.assertEqual(len(result["commands"]), 16)
        self.assertIsNone(result["pending"])


    def test_solo_can_finish_without_defense(self):
        self.fixture["frames"] = [f for f in self.fixture["frames"] if f["page"] != "defense"]
        result = self.run_synthetic("solo")
        self.assertEqual(result["status"], "finished")
        self.assertEqual(self.sender.call_count, 5)
