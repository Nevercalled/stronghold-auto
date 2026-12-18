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

    def test_spectator_battle_cannot_open_next_round(self):
        for frame in self.fixture["frames"]:
            if frame["round"] == 2 and frame["page"] == "battle":
                frame["own"] = False
        result = self.run_synthetic()
        self.assertEqual(result["reason"], "missing_battle_transition")
        self.assertEqual(self.sender.call_count, 1)

    def test_final_round_needs_its_own_combat_evidence(self):
        self.fixture["frames"] = [f for f in self.fixture["frames"]
                                  if (f["round"], f["page"]) != (6, "boss")]
        result = self.run_synthetic()
        self.assertEqual(result["reason"], "settlement_without_combat")
        self.assertNotIn("settlement", result)

    def test_stale_settlement_does_not_close_current_round(self):
        self.fixture["frames"][-2]["round"] = 5
        result = self.run_synthetic()
        self.assertEqual(result["status"], "paused")
        self.assertNotIn("settlement", result)

    def test_missing_outcome_is_not_finished(self):
        del self.fixture["frames"][-2]["result_frame"]
        result = self.run_synthetic()
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["reason"], "outcome_unknown")

    def test_reopened_match_does_not_send_or_record_twice(self):
        self.assertEqual(self.run_synthetic()["status"], "finished")
        self.sender.reset_mock()
        self.assertEqual(self.run_synthetic()["reason"], "already_settled")
        self.sender.assert_not_called()

    def test_waiting_for_teammate_sends_ready_only_once(self):
        first_ready = next(i for i, f in enumerate(self.fixture["frames"]) if f["page"] == "ready")
        shop = self.fixture["frames"][first_ready - 1]
        self.fixture["frames"][first_ready:first_ready] = [dict(shop)] * 3
        result = self.run_synthetic()
        self.assertEqual(result["status"], "finished")
        self.assertEqual(self.sender.call_count, 5)

    def test_early_joint_loss_stops_inputs_and_new_game_can_start(self):
        first_combat = next(i for i, f in enumerate(self.fixture["frames"]) if f["page"] == "battle")
        complete = self.fixture["frames"]
        self.fixture["frames"] = complete[:first_combat + 1] + [
            {"round": 2, "page": "defense"},
            {"round": 2, "page": "settlement", "result_frame": {"result": {"outcome": "loss"}}},
        ]
        loss = self.run_synthetic()
        self.assertEqual(loss["settlement"]["outcome"], "loss")
        self.assertEqual(self.sender.call_count, 1)
        self.assertEqual(self.run_synthetic()["reason"], "already_settled")
        self.assertEqual(self.sender.call_count, 1)

        self.fixture.update(game="new-game", frames=complete)
        self.assertEqual(self.run_synthetic()["settlement"]["outcome"], "win")
        self.assertEqual(self.sender.call_count, 6)

    def test_conflicting_result_metadata_never_records_a_win(self):
        final = self.fixture["frames"][-2]["result_frame"]
        for change in ({"own": False}, {"game": "other"}, {"round": 5},
                       {"id": 1}, {"page": "shop"}):
            with self.subTest(change=change):
                self.db = self.db.with_name(next(iter(change)) + ".sqlite")
                self.fixture["frames"][-2]["result_frame"] = dict(final, **change)
                result = self.run_synthetic()
                self.assertEqual(result["reason"], "settlement_context")
                self.assertNotIn("settlement", result)
                self.assertFalse(InputLedger(self.db).settled("fake", self.fixture["game"]))


class ResumeMatchTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "resume.sqlite"
        self.case = json.loads((ROOT / "samples/match-execution.json").read_text())
        self.frames = list(match_frames(self.case, ROOT / "captures"))
        self.plans = {int(k): v for k, v in self.case["plans"].items()}
        self.send = Mock()

    def execute(self, frames, resume=False, **options):
        return run_match(frames, self.plans, self.case["config"], InputLedger(self.db),
                         "fake", self.send, time.monotonic()+10, core=self.case["core"],
                         resume_game=self.case["game"] if resume else None, **options)

    def test_resume_after_combat_and_reject_stale_or_changed_plan(self):
        self.assertEqual(self.execute(self.frames[:5])["reason"], "observations_exhausted")
        self.assertEqual(self.execute(self.frames[4:], True)["reason"], "observation_context")
        self.assertEqual(self.execute(self.frames[5:])["reason"], "resume_required")
        self.case["config"]["reserve"] += 1
        self.assertEqual(self.execute(self.frames[5:], True)["reason"], "plan_changed")
        self.case["config"]["reserve"] -= 1
        self.assertEqual(self.send.call_count, 1)
        result = self.execute(self.frames[5:], True)
        self.assertEqual(result["status"], "finished")
        self.assertEqual([r["round"] for r in result["rounds"]], list(range(1, 7)))
        self.assertEqual(self.send.call_count, 6)

    def test_future_combat_cannot_poison_saved_round_on_resume(self):
        from dataclasses import replace

        final = self.frames[2]
        wrong_scene = replace(final.board.scene, frame=self.frames[4].board.scene.frame, round=5)
        wrong = replace(final, board=replace(final.board, scene=wrong_scene))
        first = self.execute([*self.frames[:4], wrong])
        self.assertEqual(first["reason"], "unexpected_combat_round")
        result = self.execute(self.frames[5:], True)
        self.assertEqual(result["status"], "finished")
        self.assertEqual(self.send.call_count, 6)

    def test_stale_combat_does_not_replace_current_round(self):
        from dataclasses import replace

        final = self.frames[9]
        self.assertEqual(final.board.scene.page, "battle")
        wrong = replace(final, board=replace(final.board, scene=replace(final.board.scene, round=1)))
        result = self.execute([*self.frames[:9], wrong, *self.frames[10:]])
        self.assertEqual(result["reason"], "missing_battle_transition")
        self.assertEqual(self.send.call_count, 2)

    def test_restart_after_ready_before_combat(self):
        self.execute(self.frames[:8])
        self.assertEqual(self.execute(self.frames[8:], True)["status"], "finished")
        self.assertEqual(self.send.call_count, 6)

    def test_crashed_sender_requires_explicit_stop_evidence(self):
        self.send.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.execute(self.frames)
        self.send.side_effect = None
        self.assertEqual(self.execute(self.frames[2:], True)["reason"], "sender_active")
        self.assertEqual(self.send.call_count, 1)
        refused = self.execute(self.frames[2:], True, sender_stopped=True)
        self.assertEqual(refused["status"], "paused")
        self.assertEqual(refused["pending"]["action"], "ready")
        self.case["frames"][4:5] = [{"round": 1, "page": "battle"}] * 2
        fresh = list(match_frames(self.case, ROOT / "captures"))[4:]
        self.assertEqual(self.execute(fresh, True, sender_stopped=True)["status"], "finished")
        self.assertEqual(self.send.call_count, 6)

    def test_restart_at_each_purchase_and_deployment_boundary(self):
        from dataclasses import replace
        from deployment_run import BoardFrame
        from round_run import RoundFrame
        target = dict(unit="角峰", bench_slot="8", cell="r2c2", facing="east")
        self.plans[1][:0] = [dict(action="purchase", unit="甲"), dict(action="deploy", target=target)]
        scene = self.frames[0].board.scene
        shop = json.loads((ROOT / "samples/rounds.json").read_text())["frames"][3:7]
        before = dict(phase="preparation", layout=scene.layout, cells={"r2c2": "empty"},
                      bench={"8": "角峰"}, remaining=2)
        direction = dict(phase="direction", layout=scene.layout, unit="角峰", cell="r2c2")
        after = dict(before, cells={"r2c2": "角峰"}, bench={"8": "empty"},
                     facings={"r2c2": "east"}, remaining=1)
        for cut in (2, 3, 4, 5, 6, 7):
            with self.subTest(cut=cut):
                self.db = self.db.with_name(f"cut-{cut}.sqlite")
                self.send.reset_mock()
                frames = []
                for item in shop:
                    item = dict(item, game=scene.game)
                    board = BoardFrame(replace(scene, page=item["page"]), {}, item["gold"])
                    frames.append(RoundFrame(board, item))
                for board in (before, direction, after):
                    page = "direction" if board == direction else "shop"
                    frames.append(RoundFrame(BoardFrame(replace(scene, page=page), board), {}))
                if cut in (3, 5, 6):
                    frames.insert(cut, frames[cut])
                frames.extend(self.frames)
                for i, frame in enumerate(frames, 1):
                    board = replace(frame.board, scene=replace(frame.board.scene, frame=i))
                    purchase = dict(frame.purchase, id=i) if "id" in frame.purchase else frame.purchase
                    frames[i-1] = RoundFrame(board, purchase)
                self.assertEqual(self.execute(frames[:cut])["status"], "paused")
                result = self.execute(frames[cut:], True)
                self.assertEqual(result["status"], "finished", result)
                self.assertEqual(self.send.call_count, 10)
                self.assertEqual(len(result["rounds"][0]["steps"]), 3)
