from copy import deepcopy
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


class StrategyFlowTest(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/growth.json").read_text(encoding="utf8"))
        demo = json.loads((ROOT / "samples/integrated.json").read_text(encoding="utf8"))
        self.config = self.case["config"]
        self.config.update(integrated=True, layouts=demo["config"]["layouts"])
        self.frames = self.case["frames"]
        layout = self.config["layouts"]["demo"]
        layout["capacity"] = 6
        for index in range(5):
            layout["cells"][f"other{index}"] = dict(terrain="high", facings={"east": []})
        for frame, source in zip(self.frames, demo["frames"]):
            frame["board"] = source["board"]
            units = frame["board"]["units"]
            units[0]["name"] = "拜松"
            for i, name in enumerate(["年", "令", "瑰盐", "流明"], 1):
                units.append(dict(id=f"other{i}", name=name, cell=f"other{i}", facing="east",
                                  terrain="high", role="support", form="normal"))
            frame["ready_allowed"] = True

    def events(self):
        return list(replay(self.case))

    def cover(self):
        for f in self.frames:
            f["board"]["units"][0].update(cell="gate", facing="east")

    def test_formation_first_then_resume_growth_and_keep_its_explanation(self):
        for mode, name in (("solo", "夕"), ("joint", "风絮")):
            with self.subTest(mode=mode):
                self.config["mode"] = mode
                self.frames[2:] = []
                for i in (3, 4, 5):
                    f = deepcopy(self.frames[1])
                    f["id"] = i
                    f["board"]["revision"] += 1
                    f["board"]["units"][0].update(cell="gate", facing="east")
                    self.frames.append(f)
                events = self.events()
                self.assertEqual([e["action"] for e in events],
                                 ["wait", "deploy", "verified", "wait", "select"])
                self.assertEqual(events[-1]["target"], name)
                self.assertEqual(events[-1]["projection"]["common"], 1 if mode == "solo" else 33)

    def test_defense_gap_only_allows_lower_risk_spending(self):
        for frame in self.frames:
            frame["board"]["units"].pop(0)
        self.assertEqual(self.events()[-1]["reason"], "formation_coverage")
        for frame in self.frames:
            frame["baseline"]["danger"] = 1
            frame["slots"][0]["forecast"]["danger"] = 1
        self.assertEqual(self.events()[-1]["target"], "夕")

    def test_unknown_or_changing_board_never_spends(self):
        self.cover()
        self.frames[1]["board"]["revision"] += 1
        self.assertEqual(self.events()[-1]["action"], "wait")
        for frame in self.frames:
            frame["board"]["layout"] = "unknown"
        self.assertEqual(self.events()[-1]["reason"], "formation_layout")

    def test_spectator_never_spends_or_changes_formation(self):
        for frame in self.frames:
            frame["own"] = False
        self.assertEqual([e["action"] for e in self.events()], ["wait", "wait"])

    def test_economy_does_not_preempt_deployment(self):
        for frame in self.frames:
            option = deepcopy(frame["slots"][0]["forecast"])
            option.update(margin=20, cost=1, duration_ms=300)
            frame.update(level=1, frozen=False, refresh_budget=1, economy={"refresh": option})
        self.assertEqual(self.events()[-1]["action"], "deploy")
        self.cover()
        event = self.events()[-1]
        self.assertEqual((event["action"], event["remaining"]), ("refresh", 4))

    def test_capacity_and_bans_constrain_projected_members(self):
        self.cover()
        self.config["layouts"]["demo"]["capacity"] = 5
        self.assertEqual(self.events()[-1]["action"], "ready")
        self.config["layouts"]["demo"]["capacity"] = 6
        self.config["plan"]["banned"] = ["年"]
        self.assertEqual(self.events()[-1]["action"], "ready")

    def test_solo_rejects_defense_and_joint_cannot_reopen_same_round(self):
        self.cover()
        self.frames.insert(0, dict(self.frames[0], page="defense", id=0))
        self.config["mode"] = "solo"
        self.assertEqual(self.events()[0]["reason"], "defense_in_solo")
        self.config["mode"] = "joint"
        self.assertEqual([e["action"] for e in self.events()], ["wait"]*3)

    def finish_purchase(self, mode):
        self.config["mode"] = mode
        self.cover()
        slot = 0 if mode == "joint" else 1
        shop = self.frames[-1]
        name = shop["slots"][slot]["name"]
        self.frames.append(dict(shop, id=3, page="detail", slot_count=4,
                                detail=dict(slot=slot, name=name, cost=2)))
        paid = deepcopy(shop)
        paid.update(id=4, gold=3, bench_free=0)
        paid["slots"][slot] = "empty"
        paid["owned"].append(name)
        paid["board"]["units"].append(dict(id="new", name=name, form="elite", cell=None,
                                           facing=None, terrain="high", role="support"))
        self.frames.extend([paid, dict(paid, id=5), dict(paid, id=6)])
        return paid

    def test_bought_trigger_is_deployed_before_ready_and_settlement(self):
        for mode in ("solo", "joint"):
            with self.subTest(mode=mode):
                del self.frames[2:]
                placed = deepcopy(self.finish_purchase(mode))
                placed["board"]["units"][-1].update(cell="other0", facing="east")
                placed["board"]["revision"] += 1
                self.frames.extend(dict(placed, id=i) for i in (7, 8, 9))
                self.frames.append(dict(placed, id=10, page="battle"))
                if mode == "joint":
                    self.frames.append(dict(placed, id=11, page="defense"))
                self.frames.append(dict(placed, id=12, page="settlement", result=dict(
                    outcome="win", covenants={"炎": dict(active=True, layers=42),
                                               "聚合": dict(active=True, layers=8)})))
                events = self.events()
                self.assertEqual([e["action"] for e in events if e["action"] != "wait"],
                                 ["select", "confirm", "verified", "deploy", "verified",
                                  "ready", "verified", "record"])
                self.assertEqual(events[5]["unit"], "new")
                self.assertEqual(events[-1]["settlement"]["common_layers"], 8)

    def test_unconfirmed_trigger_form_blocks_assumed_deployment(self):
        paid = self.finish_purchase("joint")
        paid["board"]["units"][-1]["form"] = "normal"
        self.assertEqual(self.events()[-1]["reason"], "trigger_unconfirmed")

    def test_spectator_cannot_clear_current_trigger(self):
        paid = self.finish_purchase("joint")
        self.frames.insert(4, dict(paid, own=False, round=4))
        for i, frame in enumerate(self.frames, 1):
            frame["id"] = i
        self.assertEqual(self.events()[-1]["action"], "deploy")

    def test_unknown_trigger_does_not_delay_emergency_defense(self):
        paid = self.finish_purchase("joint")
        paid["board"]["units"][-1]["form"] = "normal"
        paid["board"]["units"][0].update(cell=None, facing=None)
        event = self.events()[-1]
        self.assertEqual((event["action"], event.get("unit")), ("deploy", "a"))

    def test_last_slot_is_reserved_for_missing_front(self):
        paid = self.finish_purchase("joint")
        units = paid["board"]["units"]
        units[0].update(cell=None, facing=None)
        units.append(dict(id="extra", cell="other0", facing="east", terrain="high",
                          role="support", form="normal"))
        self.config["layouts"]["demo"]["cells"]["spare"] = dict(terrain="high", facings={"east": []})
        self.assertEqual(self.events()[-1]["unit"], "a")

    def test_preference_switch_keeps_pending_purchase_and_locked_core(self):
        self.finish_purchase("joint")
        self.frames[2]["preference"] = "clear"
        self.frames[3]["preference"] = "clear"
        events = self.events()
        self.assertEqual(events[1]["target"], "风絮")
        self.assertEqual(events[1]["slot"], events[2]["slot"])
        self.assertEqual(events[3]["reason"], "paid")
        self.assertEqual(events[-1]["unit"], "new")
        self.assertTrue(all(event["core"] == ["炎", "聚合"] for event in events))

    def test_permission_loss_during_purchase_stops_all_later_actions(self):
        self.finish_purchase("joint")
        self.frames[3]["page"] = "permission_lost"
        events = self.events()
        self.assertEqual([event["action"] for event in events],
                         ["wait", "select", "confirm", "pause", "wait", "wait"])
        self.assertEqual(events[3]["reason"], "permission_lost")
