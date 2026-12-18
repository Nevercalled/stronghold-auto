"""Read-only formation planning for annotated boards."""
from collections import Counter
from copy import deepcopy

def validate(layout, board):
    cells = layout["cells"]
    ids = set()
    occupied = set()
    for unit in board["units"]:
        if unit["id"] in ids:
            raise ValueError("duplicate unit instance")
        ids.add(unit["id"])
        cell = unit["cell"]
        if cell is None:
            if unit["facing"] is not None:
                raise ValueError("bench unit has a facing")
            continue
        if cell in occupied or unit["terrain"] != cells[cell]["terrain"]:
            raise ValueError("invalid occupied cell")
        if unit["facing"] not in cells[cell]["facings"]:
            raise ValueError("invalid facing")
        occupied.add(cell)
    if len(occupied) > layout["capacity"]:
        raise ValueError("deployment capacity exceeded")


def gaps(layout, units, boss=False):
    coverage = Counter()
    healed = set()
    positions = {}
    for unit in units:
        cell, facing = unit["cell"], unit["facing"]
        if cell is None:
            continue
        positions[unit["id"]] = cell
        lanes = layout["cells"][cell]["facings"][facing]
        if "lanes" in unit:
            lanes = unit["lanes"].get(cell, {}).get(facing, [])
        for lane in set(lanes):
            coverage[lane, unit["role"]] += 1
            if unit["role"] == "front":
                block = unit.get("block")
                if type(block) is int and block > 0:
                    coverage[lane, "block"] += block
        healed.update(unit.get("heals", {}).get(cell, {}).get(facing, []))
    needs = {(lane, role): count for lane, roles in layout["needs"].items()
             for role, count in roles.items()}
    if boss:
        for lane, roles in layout.get("boss_needs", {}).items():
            for role, count in roles.items():
                needs[lane, role] = max(needs.get((lane, role), 0), count)
    missing = {key: max(0, count - coverage[key]) for key, count in needs.items()}
    targets = layout.get("heal_targets", [])
    if boss:
        targets = layout.get("boss_heal_targets", targets)
    for target in targets:
        # Permit deploying the required unit first, then bringing it into healing range.
        missing["heal_target", target] = 2 if target not in positions else int(positions[target] not in healed)
    return missing


def growth_windows(layout, units, pairs):
    deployed = {u["id"]: u for u in units if u["cell"] is not None}
    total = 0
    for pair in pairs:
        source = deployed.get(pair["source"])
        target = deployed.get(pair["target"])
        remaining = pair.get("remaining")
        if not source or not target or type(remaining) is not int or remaining <= 0:
            continue
        front = layout["cells"][source["cell"]].get("front", {})
        if front.get(source["facing"]) == target["cell"]:
            total += remaining
    return total


def propose(layout, board, reserve):
    units = board["units"]
    boss = board.get("boss") is True
    before = gaps(layout, units, boss)
    pairs = [] if boss or any(before.values()) else board.get("growth_pairs", [])
    windows = growth_windows(layout, units, pairs) if pairs else 0

    def priority(unit):
        normal = unit.get("priority", 0)
        return unit.get("boss_priority", normal) if boss else normal

    required = board.get("required_units", ())
    occupied = {u["cell"]: u for u in units if u["cell"] is not None}
    best = None
    best_rank = None
    for unit in units:
        for cell_id, cell in layout["cells"].items():
            if cell["terrain"] != unit["terrain"]:
                continue
            displaced = occupied.get(cell_id)
            if displaced and displaced["id"] != unit["id"]:
                if (unit["cell"] is not None or not layout.get("allow_swap")
                        or displaced.get("keep") or displaced["id"] in required):
                    continue
            elif displaced is None and unit["cell"] is None and len(occupied) >= layout["capacity"]:
                continue
            for facing in cell["facings"]:
                if (unit["cell"], unit["facing"]) == (cell_id, facing):
                    continue
                placed = deepcopy(units)
                for entry in placed:
                    if entry["id"] == unit["id"]:
                        entry.update(cell=cell_id, facing=facing)
                    elif displaced and entry["id"] == displaced["id"]:
                        entry.update(cell=None, facing=None)
                after = gaps(layout, placed, boss)
                if any(after[key] > count for key, count in before.items()):
                    continue
                swap = displaced and displaced["id"] != unit["id"]
                gain = priority(unit) - priority(displaced) if swap else 0
                improvement = sum(before.values()) - sum(after.values())
                growth = growth_windows(layout, placed, pairs) - windows if pairs else 0
                needed = not any(before.values()) and unit["id"] in required and unit["cell"] is None and not swap
                if not needed and improvement < 1 and gain < 1 and (growth <= 0 or swap or unit["cell"] is None):
                    continue
                action = "swap" if swap else "deploy" if unit["cell"] is None else (
                    "turn" if unit["cell"] == cell_id else "move")
                rank = (improvement, needed, gain, growth, not swap, priority(unit))
                if best_rank is None or rank > best_rank:
                    best_rank = rank
                    best = (dict(action=action, unit=unit["id"], cell=cell_id, facing=facing,
                                 displaced=displaced["id"] if swap else None), placed, board["gold"])
    if best or any(before.values()) or set(required) - {u["id"] for u in occupied.values()}:
        return best
    for offer in board.get("promotions", []):
        cost = offer["cost"]
        if offer.get("legal") is not True or type(cost) is not int or not 0 <= cost <= board["gold"] - reserve:
            continue
        promoted = deepcopy(units)
        for entry in promoted:
            if entry["id"] == offer["unit"] and entry["form"] == offer["from"] and (
                    entry["cell"] is not None and offer["to"] != offer["from"]):
                entry["form"] = offer["to"]
                return (dict(action="promote", unit=entry["id"], form=offer["to"], cost=cost),
                        promoted, board["gold"] - cost)
    return None


class FormationReplay:
    def __init__(self, layouts, config):
        self.layouts = layouts
        self.config = config
        self.previous = None
        self.pending = None
        self.attempts = 0
        self.last = -1
        self.game = None
        self.stopped = False
        self.ready_round = None
        self.trigger_round = None
        self.triggers = {}

    def required_units(self, board):
        required = set()
        for name, form in self.triggers.items():
            matches = [u for u in board["units"] if u.get("name") == name and u["form"] == form]
            if len(matches) != 1:
                return None
            required.add(matches[0]["id"])
        return required

    def spending_policy(self, frame):
        """Gate optional spending before the shop core commits to an action."""
        board = frame.get("board")
        identity = frame["game"], frame.get("round")
        gold = frame.get("gold")
        if (not board or board["layout"] not in self.layouts or type(gold) is not int
                or self.previous != (identity, board, gold)):
            return "hold"
        layout = self.layouts[board["layout"]]
        required = self.required_units(board)
        boss = board.get("boss") is True
        missing = gaps(layout, board["units"], boss)
        deployed = {u["id"] for u in board["units"] if u["cell"] is not None}
        if not any(missing.values()) and (required is None or required - deployed):
            return "hold"
        if not boss and not any(missing.values()):
            return "normal"
        plan = propose(layout, dict(board, gold=gold, required_units=required or set()),
                       self.config.get("reserve", 0))
        if plan:
            after = gaps(layout, plan[1], boss)
            if sum(after.values()) < sum(missing.values()) or (boss and plan[0]["action"] == "swap"):
                return "hold"
        return "defense" if any(missing.values()) else "normal"

    def step(self, frame):
        if self.stopped:
            return {"action": "wait", "reason": "formation_paused"}
        result = self._step(frame)
        self.stopped = result["action"] == "pause"
        return result

    def _step(self, frame):
        board = frame.get("board")
        identity = frame["game"], frame.get("round")
        if self.game is None:
            self.game = frame["game"]
        if frame["id"] <= self.last:
            return {"action": "wait", "reason": "stale_frame"}
        self.last = frame["id"]
        if frame["game"] != self.game:
            return {"action": "pause", "reason": "identity"}
        if frame["page"] in ("stop", "disconnected", "permission_lost"):
            return {"action": "pause", "reason": frame["page"]}
        if self.pending:
            expected_id, layout_id, units, gold, revision, boss = self.pending
            if not frame.get("own") or identity != expected_id:
                return {"action": "pause", "reason": "formation_context"}
            if board and (board.get("boss") is True) != boss:
                return {"action": "pause", "reason": "formation_phase"}
            if board and board["layout"] != layout_id:
                return {"action": "pause", "reason": "formation_layout"}
            if (frame["page"] == "shop" and board and board["revision"] > revision
                    and {u["id"]: u for u in board["units"]} == {u["id"]: u for u in units}
                    and len(board["units"]) == len(units)
                    and frame.get("gold") == gold):
                self.pending = None
                self.previous = None
                self.attempts = 0
                return {"action": "verified", "reason": "formation_verified"}
            self.attempts += 1
            return ({"action": "wait", "reason": "formation_resample"} if self.attempts <= 2
                    else {"action": "pause", "reason": "formation_unverified"})
        if frame["page"] != "shop" or not frame.get("own"):
            self.previous = None
            return {"action": "wait", "reason": "formation_page"}
        if self.ready_round == identity:
            return {"action": "wait", "reason": "ready_already_sent"}
        if not board or board["layout"] not in self.layouts:
            self.previous = None
            return {"action": "wait", "reason": "formation_layout"}
        layout = self.layouts[board["layout"]]
        validate(layout, board)
        # Compare a coherent board snapshot before proposing an action.
        state = identity, board, frame.get("gold")
        stable = state == self.previous
        self.previous = state
        if not stable:
            return {"action": "wait", "reason": "formation_first_frame"}
        gold = frame.get("gold")
        if type(gold) is not int or gold < 0:
            return {"action": "wait", "reason": "formation_funds_unknown"}
        required = self.required_units(board)
        uncovered = any(gaps(layout, board["units"], board.get("boss") is True).values())
        if required is None and not uncovered:
            return {"action": "wait", "reason": "trigger_unconfirmed"}
        reserve = self.config.get("reserve", 0)
        if frame.get("remaining_ms", 0) >= self.config["budget_ms"]:
            plan = propose(layout, dict(board, gold=gold, required_units=required or set()), reserve)
            if plan:
                action, units, balance = plan
                self.pending = (identity, board["layout"], units, balance, board["revision"],
                                board.get("boss") is True)
                return dict(action, reason="formation_plan")
        if uncovered:
            return {"action": "wait", "reason": "formation_coverage"}
        if required - {u["id"] for u in board["units"] if u["cell"] is not None}:
            return {"action": "wait", "reason": "trigger_not_deployed"}
        if frame.get("ready_allowed") is True:
            self.ready_round = identity
            return {"action": "ready", "reason": "formation_checked"}
        return {"action": "wait", "reason": "formation_complete"}
