"""Coordinate a complete planned match over one observation stream and input ledger."""
from itertools import chain
import time

from round_run import ContextChanged, run_round
from settlement import summarize

COMBAT = {"battle", "defense", "boss"}
INTERRUPTIONS = {"stop", "disconnected", "permission_lost"}


class ObservationStream:
    def __init__(self, observations, deadline, mode):
        self.source = iter(observations)
        self.deadline = deadline
        self.mode = mode
        self.last = None
        self.identity = None
        self.combat_rounds = set()
        self.phases = []

    def __iter__(self):
        return self

    def __next__(self):
        if time.monotonic() >= self.deadline:
            raise ContextChanged("deadline")
        frame = next(self.source)
        scene = frame.board.scene
        identity = scene.game, scene.layout, scene.size
        if self.identity is None:
            self.identity = identity
        if (identity != self.identity or scene.frame < 0
                or (self.last is not None and scene.frame <= self.last.board.scene.frame)):
            raise ContextChanged("observation_context")
        if scene.page in INTERRUPTIONS:
            raise ContextChanged(scene.page)
        if scene.page == "defense" and self.mode != "joint":
            raise ContextChanged("defense_in_solo")
        self.last = frame
        phase = {"round": scene.round, "page": scene.page}
        if not self.phases or self.phases[-1] != phase:
            self.phases.append(phase)
        if scene.page in COMBAT and scene.round > 0:
            self.combat_rounds.add(scene.round)
        return frame


def run_match(observations, round_plans, config, ledger, device, send, deadline, *, core=()):
    """Run declared round plans; wait through combat and record one final result."""
    mode = config["mode"]
    if mode not in ("solo", "joint"):
        raise ValueError("unknown mode")
    if not round_plans or any(type(number) is not int or number <= 0 for number in round_plans):
        raise ValueError("expected round plans keyed by positive integer")
    stream = ObservationStream(observations, deadline, mode)
    completed = []
    closed = 0
    warnings = []

    def result(status, reason, settlement=None):
        output = dict(status=status, reason=reason, mode=mode, rounds=completed,
                      phases=stream.phases, warnings=warnings, pending=ledger.pending(device))
        if settlement is not None:
            output["settlement"] = settlement
        return output

    def finish(frame, interrupted=False):
        if frame.board.scene.own is not True:
            return result("paused", "settlement_ownership")
        if not stream.combat_rounds:
            return result("paused", "settlement_without_combat")
        unresolved = interrupted or ledger.pending(device) is not None
        reason = "unresolved" if unresolved else "settled"
        summary = summarize(frame.purchase, core, reason)
        return result("paused" if unresolved else "finished", reason, summary)

    if ledger.pending(device):
        return result("paused", "reconciliation_required")
    try:
        for frame in stream:
            scene = frame.board.scene
            if scene.page == "settlement":
                return finish(frame)
            if scene.page == "ready_warning":
                return result("paused", "funds_warning")
            if scene.page != "shop" or not scene.own:
                continue
            if scene.round <= 0:
                continue
            if scene.round <= closed or scene.round in stream.combat_rounds:
                if "ignored_closed_round_shop" not in warnings:
                    warnings.append("ignored_closed_round_shop")
                continue
            if closed and closed not in stream.combat_rounds:
                return result("paused", "missing_battle_transition")
            if scene.round != (closed + 1 if closed else min(round_plans)):
                return result("paused", "unexpected_round")
            round_plan = round_plans.get(scene.round)
            if round_plan is None:
                return result("paused", "round_plan_missing")
            detail = run_round(chain((frame,), stream), round_plan, config,
                               ledger, device, send, deadline)
            completed.append({"round": scene.round, **detail})
            if detail["status"] != "verified":
                if stream.last and stream.last.board.scene.page == "settlement":
                    return finish(stream.last, interrupted=True)
                return result("paused", detail["reason"])
            closed = scene.round
    except ContextChanged as error:
        return result("paused", str(error))
    return result("paused", "observations_exhausted")
