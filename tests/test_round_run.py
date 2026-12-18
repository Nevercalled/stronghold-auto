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


class PurchaseContextTests(unittest.TestCase):
    def test_bad_purchase_context_never_sends(self):
        from board16 import LAYOUT
        from deployment_run import BoardFrame
        from execution import Scene
        from round_run import RoundFrame

        case = json.loads((ROOT / "samples/rounds.json").read_text(encoding="utf8"))
        plan = [{"action": "purchase", "unit": "甲"}, {"action": "ready", "requirements": {}}]
        for layout, size, conflict in [
            ("unknown", (1600, 900), {}), (LAYOUT, (2400, 1080), {}),
            *((LAYOUT, (1600, 900), change) for change in
              [{"gold": 4}, {"own": False}, {"game": "other"}, {"id": 0}, {"page": "detail"}]),
        ]:
            with self.subTest(layout=layout, size=size, conflict=conflict), TemporaryDirectory() as tmp:
                sender = Mock()
                frames = []
                for item in case["frames"][3:5]:
                    scene = Scene("demo", item["id"], 1, "shop", layout, size, True)
                    frames.append(RoundFrame(BoardFrame(scene, {}, 5), dict(item, **conflict)))
                result = run_round(frames, plan, case["config"], InputLedger(Path(tmp)/"test.db"),
                                   "fake", sender, time.monotonic()+10)
                sender.assert_not_called()
                self.assertEqual(result["reason"], "purchase_context")

    def test_deploy_reuses_verified_purchase_frame_without_an_extra_shop_capture(self):
        from board16 import LAYOUT
        from deployment_run import BoardFrame
        from execution import Scene
        from round_run import RoundFrame

        case = json.loads((ROOT / "samples/rounds.json").read_text(encoding="utf8"))
        shop = case["frames"][3:7]
        for item in shop:
            item["gold"] = 0 if item["id"] == 7 else 2
        before = {"phase": "preparation", "layout": LAYOUT, "bench": {"8": "甲"},
                  "cells": {"r2c2": "empty"}, "remaining": 2}
        selected = {"phase": "direction", "layout": LAYOUT, "unit": "甲", "cell": "r2c2"}
        placed = {"phase": "preparation", "layout": LAYOUT, "bench": {"8": "empty"},
                  "cells": {"r2c2": "甲"}, "facings": {"r2c2": "east"}, "remaining": 1}
        frames = [RoundFrame(BoardFrame(Scene("demo", row["id"], 1, row["page"],
                                               LAYOUT, (1600, 900), True),
                                        before if row["id"] == 7 else {}, row["gold"]), row)
                  for row in shop]
        for number, page, board in ((8, "direction", selected), (9, "shop", placed),
                                    (10, "shop", placed), (11, "shop", placed), (12, "battle", {})):
            view = Scene("demo", number, 1, page, LAYOUT, (1600, 900), True)
            frames.append(RoundFrame(BoardFrame(view, board, 0), {}))
        plan = [{"action": "purchase", "unit": "甲"},
                {"action": "deploy", "target": dict(unit="甲", bench_slot="8", cell="r2c2", facing="east")},
                {"action": "ready", "requirements": {"r2c2": ["甲", "east"]}}]
        sender = Mock()
        with TemporaryDirectory() as folder:
            result = run_round(iter(frames), plan, dict(case["config"], reserve=0),
                               InputLedger(Path(folder) / "round.sqlite"), "fake", sender,
                               time.monotonic()+10)
        self.assertEqual(result["status"], "verified")
        self.assertEqual([call.args[1] for call in sender.call_args_list],
                         ["tap", "tap", "swipe", "swipe", "tap"])
