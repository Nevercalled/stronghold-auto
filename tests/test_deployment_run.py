from dataclasses import replace
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock

from board16 import LAYOUT, observe_board
from deployment_run import BoardFrame, deploy_once
from execution import InputLedger, Scene

ROOT = Path(__file__).resolve().parents[1]


class DeploymentExecutionTest(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads((ROOT / "samples/board-placements.json").read_text(encoding="utf8"))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "deployment.sqlite"
        self.ledger = InputLedger(self.path)

    def scene_frames(self, case):
        paths = [ROOT / "captures" / case[key] for key in ("before", "selection", "after")]
        if not all(path.exists() for path in paths):
            self.skipTest("local placement captures")
        return [BoardFrame(Scene("demo", i + 1, 1, page, LAYOUT, (1600, 900), True),
                           observe_board(path))
                for i, (path, page) in enumerate(zip(paths, ("shop", "direction", "shop")))]

    def execute(self, frames, case, send, ledger=None):
        target = {key: case[key] for key in ("unit", "bench_slot", "cell", "facing")}
        return deploy_once(frames, target, ledger or self.ledger, "fake", send, time.monotonic()+10)

    def test_drag_then_facing(self):
        for index, case in enumerate(self.cases[:2]):
            send = Mock()
            ledger = InputLedger(self.path.with_name(f"{index}.sqlite"))
            self.assertEqual(self.execute(self.scene_frames(case), case, send, ledger), "verified")
            self.assertEqual([call.args[1] for call in send.call_args_list], ["swipe", "swipe"])
            self.assertIsNone(ledger.pending("fake"))

    def test_wrong_tile_suppresses_facing(self):
        case = self.cases[0]
        frames = self.scene_frames(case)
        frames[1] = replace(frames[1], board=dict(frames[1].board, cell="r3c1"))
        send = Mock()
        self.assertEqual(self.execute(frames, case, send), "wrong_target")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(self.ledger.pending("fake")["action"], "deployment_drag")

    def test_after_facing_timeout_no_reissue(self):
        case = self.cases[0]
        frames = self.scene_frames(case)
        send = Mock(side_effect=[None, subprocess.TimeoutExpired("fake", 1)])
        self.assertEqual(self.execute(frames, case, send), "unknown")
        reopened = InputLedger(self.path)
        self.assertEqual(reopened.pending("fake")["action"], "deployment_face")
        self.assertEqual(self.execute(frames, case, send, reopened), "reconciliation_required")
        self.assertEqual(send.call_count, 2)

    def test_new_round_suppresses_facing(self):
        case = self.cases[0]
        frames = self.scene_frames(case)
        frames[1] = replace(frames[1], scene=replace(frames[1].scene, round=2))
        send = Mock()
        self.assertEqual(self.execute(frames, case, send), "context_changed")
        self.assertEqual(send.call_count, 1)


    def test_ready_checks_gold_and_requires_a_battle_observation(self):
        from deployment_run import prepare_once
        from capture_run import observed_purchase

        prep_path = ROOT / "captures/1797249594861966900.png"
        battle_path = ROOT / "captures/1797249607763155900.png"
        if not prep_path.exists() or not battle_path.exists():
            self.skipTest("local preparation and battle captures")
        scene = Scene("demo", 1, 1, "shop", LAYOUT, (1600, 900), True)
        prep = BoardFrame(scene, observe_board(prep_path), int(observed_purchase(prep_path)["gold"]))
        second = replace(prep, scene=replace(scene, frame=2))
        battle = BoardFrame(replace(scene, frame=3, page=observed_purchase(battle_path)["page"]), {})
        needed = {"r2c2": ("角峰", "east"), "r3c1": ("灰喉", "east")}
        send = Mock()
        self.assertIsNone(prep.board["facings"]["r3c1"])
        self.assertEqual(prepare_once([prep, second, battle], needed, self.ledger,
                                      "fake", send, time.monotonic()+10), "already_started")
        send.assert_not_called()

        # Synthetic facing evidence exercises the positive path independently.
        full_board = {**prep.board, "facings": {**prep.board["facings"], "r3c1": "east"}}
        prep = replace(prep, board=full_board)
        second = replace(second, board=full_board)
        self.assertEqual(prepare_once([replace(prep, gold=1), second, battle], needed, self.ledger,
                                      "fake", send, time.monotonic()+10), "already_started")
        send.assert_not_called()
        self.assertEqual(prepare_once([prep, second, battle], needed, self.ledger,
                                      "fake", send, time.monotonic()+10), "verified")
        send.assert_called_once_with("fake", "tap", (1488, 143))
