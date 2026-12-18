import unittest

from formation import FormationReplay, gaps, propose


def unit(name, role, cell, facing="east", **fields):
    return dict(id=name, role=role, cell=cell, facing=facing if cell else None,
                terrain="ground" if role == "front" else "high", form="normal", **fields)


class PositionTests(unittest.TestCase):
    def setUp(self):
        self.layout = dict(capacity=3, allow_swap=True,
                           needs={"main": {"front": 1, "damage": 1, "block": 2}},
                           heal_targets=["tank", "carry"], cells={
            "gate": dict(terrain="ground", facings={"east": ["main"]}),
            "back": dict(terrain="high", facings={"east": ["main"], "west": ["main"]},
                         front={"east": "gate", "west": "side"}),
            "side": dict(terrain="high", facings={"east": ["main"], "west": []})})
        self.tank = unit("tank", "front", "gate", block=2)
        self.carry = unit("carry", "damage", "back")
        self.medic = unit("medic", "heal", "side", heals={"side": {"east": ["gate", "back"],
                                                                    "west": ["gate"]}})
        self.units = [self.tank, self.carry, self.medic]
        self.board = dict(units=self.units, gold=3, revision=1, layout="demo")

    def plan(self):
        return propose(self.layout, self.board, 0)

    def test_turn_healer_to_cover_carry_before_ready(self):
        self.medic["facing"] = "west"
        action, placed, _ = self.plan()
        self.assertEqual((action["action"], action["unit"], action["facing"]),
                         ("turn", "medic", "east"))
        self.assertFalse(any(gaps(self.layout, placed).values()))

    def test_range_is_specific_to_the_operator(self):
        self.carry["lanes"] = {"back": {"east": [], "west": ["main"]}}
        self.assertEqual(self.plan()[0]["facing"], "west")

    def test_missing_block_or_healing_prevents_ready(self):
        for change in ("block", "heals"):
            with self.subTest(change=change):
                member = self.tank if change == "block" else self.medic
                value = member.pop(change)
                planner = FormationReplay({"demo": self.layout}, {"budget_ms": 1000})
                frame = dict(game="g", round=1, page="shop", board=self.board, gold=3,
                             own=True, remaining_ms=500, ready_allowed=True)
                planner.step(dict(frame, id=1))
                self.assertEqual(planner.step(dict(frame, id=2))["reason"], "formation_coverage")
                member[change] = value

    def test_growth_turn_requires_future_trigger_and_preserves_damage(self):
        self.board["growth_pairs"] = [dict(source="carry", target="medic", remaining=1)]
        action = self.plan()[0]
        self.assertEqual((action["action"], action["facing"]), ("turn", "west"))
        self.carry["lanes"] = {"back": {"east": ["main"]}}
        self.assertIsNone(self.plan())
        del self.carry["lanes"]
        self.board["growth_pairs"][0]["remaining"] = 0
        self.assertIsNone(self.plan())

    def test_boss_swap_needs_healing_and_cannot_trade_block_for_priority(self):
        self.units.append(unit("boss-dps", "damage", None, boss_priority=5))
        self.units.append(unit("weak", "front", None, block=1, boss_priority=9))
        self.assertIsNone(self.plan())
        self.board["boss"] = True
        self.layout["boss_heal_targets"] = ["tank", "boss-dps"]
        self.board["growth_pairs"] = [dict(source="carry", target="medic", remaining=1)]
        action = self.plan()[0]
        self.assertEqual((action["action"], action["unit"], action["displaced"]),
                         ("swap", "boss-dps", "carry"))
        self.layout["boss_heal_targets"] = ["tank", "carry"]
        self.assertIsNone(self.plan())

    def test_boss_requirements_do_not_erase_existing_lane_defenses(self):
        self.layout["boss_needs"] = {"main": {"damage": 1}}
        self.tank["block"] = 1
        self.assertEqual(gaps(self.layout, self.units, True)["main", "block"], 1)

    def test_boss_transition_during_turn_requires_reassessment(self):
        self.medic["facing"] = "west"
        planner = FormationReplay({"demo": self.layout}, {"budget_ms": 1000})
        frame = dict(game="g", round=1, page="shop", board=self.board, gold=3,
                     own=True, remaining_ms=3000, ready_allowed=True)
        planner.step(dict(frame, id=1))
        self.assertEqual(planner.step(dict(frame, id=2))["action"], "turn")
        self.board.update(boss=True, revision=2)
        self.medic["facing"] = "east"
        self.assertEqual(planner.step(dict(frame, id=3))["action"], "pause")

    def test_safe_move_reaches_both_healing_targets(self):
        self.medic["heals"] = {"ledge": {"east": ["gate", "back"]}}
        self.layout["cells"]["ledge"] = dict(terrain="high", facings={"east": []})
        action = self.plan()[0]
        self.assertEqual((action["action"], action["unit"], action["cell"]),
                         ("move", "medic", "ledge"))
