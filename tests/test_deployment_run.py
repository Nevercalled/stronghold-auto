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


class DeploymentFixture(unittest.TestCase):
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


class DeploymentExecutionTest(DeploymentFixture):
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


class RecoveryTests(DeploymentFixture):
    def setUp(self):
        super().setUp()
        self.case = self.cases[0]
        self.send = Mock(side_effect=subprocess.TimeoutExpired("fake", 1))
        self.before = dict(layout=LAYOUT, phase="preparation", cells={"r2c2": "empty"},
                           bench={"8": "角峰"}, remaining=2)
        self.direction = dict(layout=LAYOUT, phase="direction", unit="角峰", cell="r2c2")
        self.after = dict(self.before, cells={"r2c2": "角峰"}, bench={"8": "empty"},
                          remaining=1, facings={"r2c2": "east"})

    def frame(self, i, board, page="shop"):
        return BoardFrame(Scene("demo", i, 1, page, LAYOUT, (1600, 900), True), board, 0)

    def recover(self, *frames):
        from deployment_run import recover_board
        return recover_board(frames, InputLedger(self.path), "fake", self.send, time.monotonic()+10)

    def test_drag_timeout_resumes_only_facing(self):
        self.assertEqual(self.execute([self.frame(1, self.before)], self.case, self.send), "unknown")
        self.send.side_effect = None
        direction = self.frame(2, self.direction, "direction")
        self.assertNotEqual(self.recover(direction, direction), "verified")
        self.assertNotEqual(self.recover(direction, self.frame(3, dict(self.direction, cell="wrong"),
                                                             "direction")), "verified")
        self.assertEqual(self.send.call_count, 1)
        self.assertEqual(self.recover(direction, self.frame(3, self.direction, "direction"),
                                      self.frame(4, self.after)), "verified")
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.send.call_args.args[2], (695, 350, 955, 350, 640))
        self.assertIsNone(self.ledger.pending("fake"))

    def test_face_timeout_requires_two_valid_results(self):
        self.send.side_effect = [None, subprocess.TimeoutExpired("fake", 1)]
        self.assertEqual(self.execute([self.frame(1, self.before), self.frame(2, self.direction,
                                     "direction")], self.case, self.send), "unknown")
        first = self.frame(3, self.after)
        for bad in (dict(remaining=2), dict(bench={"8": "角峰"}), dict(facings={"r2c2": "west"})):
            self.assertNotEqual(self.recover(first, self.frame(4, dict(self.after, **bad))), "verified")
        self.assertEqual(self.recover(first, self.frame(4, self.after)), "verified")
        self.assertEqual(self.send.call_count, 2)

    def test_ready_timeout_never_retaps(self):
        from deployment_run import prepare_once
        result = prepare_once([self.frame(i, self.after) for i in (1, 2)],
                              {"r2c2": ("角峰", "east")}, self.ledger, "fake", self.send,
                              time.monotonic()+10)
        self.assertEqual(result, "unknown")
        first = self.frame(3, {}, "ready")
        final = self.frame(4, {}, "battle")
        for bad in (dict(own=False), dict(round=2), dict(game="other"), dict(page="ready_warning")):
            self.assertNotEqual(self.recover(first, replace(final, scene=replace(final.scene, **bad))),
                                "verified")
        self.assertEqual(self.recover(first, final), "verified")
        self.assertEqual(self.send.call_count, 1)


class PhoneDeploymentReplayTests(unittest.TestCase):
    def test_phone_target_coordinates_and_wrong_neighbor(self):
        from board20 import LAYOUT, SIZE, MOVES, observe_board
        from vision import inspect_replay

        folder = ROOT / "build/live-deploy-kaigaku"
        filenames = ("0001.png", "drag-after-1.png", "face-guard.png", "face-after-2.png")
        if not all((folder / name).is_file() for name in filenames):
            self.skipTest("local 2400x1080 phone placement captures")
        target = dict(unit="角峰", bench_slot="8", cell="left-ground", facing="east")
        before, wrong, correct, after = [
            BoardFrame(Scene("demo", i + 1, 1, inspect_replay(folder / name)["page"],
                             LAYOUT, SIZE, True), observe_board(folder / name))
            for i, name in enumerate(filenames)
        ]
        self.assertEqual(wrong.board["cell"], "left-upper-ground")
        self.assertEqual(correct.board["cell"], "left-ground")
        with TemporaryDirectory() as folder:
            for direction, expected in ((wrong, "wrong_target"), (correct, "verified")):
                ledger = InputLedger(Path(folder) / (expected + ".sqlite"))
                send = Mock()
                result = deploy_once(iter((before, direction, after)), target, ledger,
                                     "fake", send, time.monotonic()+10)
                self.assertEqual(result, expected)
                moves = MOVES["8", "left-ground", "east"]
                self.assertEqual([call.args[2] for call in send.call_args_list],
                                 list(moves if expected == "verified" else moves[:1]))

    def test_phone_purchase_receipt_is_the_first_deployment_frame(self):
        from unittest.mock import patch

        from board20 import LAYOUT, SIZE, observe_board
        from play import Replay, buy

        paths = [ROOT / "captures" / f"{stamp}.png" for stamp in
                 (1797401523619747000, 1797401525662554000, 1797401528569348000, 1797401531591656000)]
        direction = ROOT / "build/live-deploy-kaigaku/face-guard.png"
        placed = ROOT / "build/live-deploy-kaigaku/face-after-2.png"
        if not all(path.is_file() for path in [*paths, direction, placed]):
            self.skipTest("local purchase-to-placement phone captures")
        labels = ["极速模拟", "刷新", "收起", "休息一下"]
        cards = ["盟约之币", "褐果", "摆渡人", "角峰"]
        numbers = [6, 1, 1, 2, 2, 2]
        initial = (numbers, cards, labels)
        confirmed = (numbers, cards[:3] + ["确认购买"], ["角峰"])
        paid = ([4, 1, 1, 2, 2, None], cards[:3] + [""], labels)
        with patch("play.snapshot", side_effect=[initial, initial, confirmed, paid]):
            receipt = buy(Replay(paths), ["角峰"], reserve=4)
        self.assertEqual(receipt, paths[-1])

        frames = [BoardFrame(Scene("demo", n, 1, page, LAYOUT, SIZE, True), observe_board(path))
                  for n, (path, page) in enumerate(zip(
                      (receipt, direction, placed), ("shop", "direction", "shop"), strict=True), 4)]
        target = dict(unit="角峰", bench_slot="8", cell="left-ground", facing="east")
        with TemporaryDirectory() as folder:
            ledger = InputLedger(Path(folder) / "deployment.sqlite")
            send = Mock()
            self.assertEqual(deploy_once(iter(frames), target, ledger, "fake",
                                         send, time.monotonic()+10), "verified")
            self.assertEqual(send.call_count, 2)
