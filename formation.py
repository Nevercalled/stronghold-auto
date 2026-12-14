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


def gaps(layout, units):
    coverage = Counter()
    for unit in units:
        if unit["cell"] is not None:
            cell = layout["cells"][unit["cell"]]
            for lane in cell["facings"][unit["facing"]]:
                coverage[lane, unit["role"]] += 1
    return {(lane, role): max(0, count - coverage[lane, role])
            for lane, roles in layout["needs"].items()
            for role, count in roles.items()}


def propose(layout, board, reserve):
    units = board["units"]
    before = gaps(layout, units)
    occupied = {u["cell"]: u for u in units if u["cell"] is not None}
    best = None
    best_rank = None
    for unit in units:
        for cell_id, cell in layout["cells"].items():
            if cell["terrain"] != unit["terrain"]:
                continue
            displaced = occupied.get(cell_id)
            if displaced and displaced["id"] != unit["id"]:
                if unit["cell"] is not None or not layout.get("allow_swap") or displaced.get("keep"):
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
                after = gaps(layout, placed)
                if any(after[key] > count for key, count in before.items()):
                    continue
                swap = displaced and displaced["id"] != unit["id"]
                gain = unit.get("priority", 0) - displaced.get("priority", 0) if swap else 0
                improvement = sum(before.values()) - sum(after.values())
                if improvement < 1 and (not swap or gain < 1):
                    continue
                action = "swap" if swap else "deploy" if unit["cell"] is None else (
                    "turn" if unit["cell"] == cell_id else "move")
                rank = (improvement, not swap, gain, unit.get("priority", 0))
                if best_rank is None or rank > best_rank:
                    best_rank = rank
                    best = (dict(action=action, unit=unit["id"], cell=cell_id, facing=facing,
                                 displaced=displaced["id"] if swap else None), placed, board["gold"])
    if best or any(before.values()):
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
            expected_id, layout_id, units, gold, revision = self.pending
            if not frame.get("own") or identity != expected_id:
                return {"action": "pause", "reason": "formation_context"}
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
        reserve = self.config.get("reserve", 0)
        if frame.get("remaining_ms", 0) >= self.config["budget_ms"]:
            plan = propose(layout, dict(board, gold=gold), reserve)
            if plan:
                action, units, balance = plan
                self.pending = identity, board["layout"], units, balance, board["revision"]
                return dict(action, reason="formation_plan")
        if any(gaps(layout, board["units"]).values()):
            return {"action": "wait", "reason": "formation_coverage"}
        if frame.get("ready_allowed") is True:
            self.ready_round = identity
            return {"action": "ready", "reason": "formation_checked"}
        return {"action": "wait", "reason": "formation_complete"}
