"""Coordinate a complete planned match over one observation stream and input ledger."""
from itertools import chain
import time

from round_run import ContextChanged, run_round
from settlement import summarize

COMBAT = {"battle", "defense", "boss"}
INTERRUPTIONS = {"stop", "disconnected", "permission_lost"}


class ObservationStream:
    def __init__(self, observations, deadline, mode, ledger, device):
        self.ledger = ledger
        self.device = device
        self.source = iter(observations)
        self.deadline = deadline
        self.mode = mode
        self.last = None
        self.identity = None
        self.combat_rounds = set()
        self.active_round = 0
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
        combat = scene.own is True and scene.page in COMBAT and scene.round > 0
        if combat and scene.round > self.active_round:
            raise ContextChanged("unexpected_combat_round")
        combat = combat and scene.round == self.active_round
        if not self.ledger.observe_match(self.device, scene, combat):
            raise ContextChanged("observation_context")
        self.last = frame
        phase = {"round": scene.round, "page": scene.page}
        if not self.phases or self.phases[-1] != phase:
            self.phases.append(phase)
        if combat:
            self.combat_rounds.add(scene.round)
        return frame


INPUTS = {"purchase": ("select", "confirm"), "deploy": ("deployment_drag", "deployment_face"),
          "ready": ("ready",)}


def restore_steps(plans, history, pending):
    """Match the exact verified input prefix, including both halves of two-step actions."""
    completed, steps = [], []
    index = 0
    for number, plan in sorted(plans.items()):
        for step in plan:
            for offset, action in enumerate(INPUTS[step["action"]]):
                if index == len(history):
                    if pending:
                        if (pending["round"], pending["action"]) != (number, action):
                            raise ContextChanged("pending_mismatch")
                    elif offset:
                        raise ContextChanged("incomplete_action")
                    return completed, steps
                if history[index] != (number, action):
                    raise ContextChanged("history_mismatch")
                index += 1
            steps.append({"action": step["action"], "result": "verified"})
        completed.append(dict(round=number, status="verified", reason="ready_verified", steps=steps))
        steps = []
    if index != len(history) or pending:
        raise ContextChanged("history_mismatch")
    return completed, steps


def run_match(observations, round_plans, config, ledger, device, send, deadline, *, core=(),
              resume_game=None, sender_stopped=False):
    """Run declared round plans; wait through combat and record one final result."""
    mode = config["mode"]
    if mode not in ("solo", "joint"):
        raise ValueError("unknown mode")
    if not round_plans or any(type(number) is not int or number <= 0 for number in round_plans):
        raise ValueError("expected round plans keyed by positive integer")
    source = iter(observations)
    stream = ObservationStream(source, deadline, mode, ledger, device)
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
        if frame.board.scene.round != closed or closed not in stream.combat_rounds:
            return result("paused", "settlement_without_combat")
        if (not frame.matches_scene()
                or frame.purchase.get("round", closed) not in (closed, str(closed))):
            return result("paused", "settlement_context")
        unresolved = interrupted or ledger.pending(device) is not None
        reason = "unresolved" if unresolved else "settled"
        summary = summarize(frame.purchase, core, reason)
        if unresolved:
            return result("paused", reason, summary)
        if summary["outcome"] == "unknown":
            return result("paused", "outcome_unknown", summary)
        if not ledger.record_settlement(device, frame.board.scene.game, summary):
            return result("paused", "already_settled")
        return result("finished", reason, summary)

    pending = ledger.pending(device)
    if pending and (resume_game is None or pending["game"] != resume_game):
        return result("paused", "reconciliation_required")
    if pending and pending["status"] == "started" and not sender_stopped:
        return result("paused", "sender_active")
    if time.monotonic() >= deadline:
        return result("paused", "deadline")
    first = next(source, None)
    if first is None:
        return result("paused", "observations_exhausted")
    initial = first.board.scene
    if resume_game is not None and resume_game != initial.game:
        return result("paused", "observation_context")
    if ledger.settled(device, initial.game):
        return result("paused", "already_settled")
    plan = [round_plans, config, core, initial.layout, initial.size]
    state = ledger.open_match(device, initial.game, plan, resume_game is not None)
    if isinstance(state, str):
        return result("paused", state)
    last, combat, history = state
    if initial.frame <= last:
        return result("paused", "observation_context")
    if combat:
        stream.combat_rounds.add(combat)
    stream.source = chain((first,), source)
    try:
        completed, prefix = restore_steps(round_plans, history, pending)
        if completed:
            closed = completed[-1]["round"]
        stream.active_round = closed or (pending["round"] if pending else 0)
        for frame in stream:
            scene = frame.board.scene
            if pending and (scene.round != pending["round"] or scene.own is not True):
                return result("paused", "recovery_context")
            if scene.page == "settlement":
                return finish(frame)
            if scene.page == "ready_warning":
                return result("paused", "funds_warning")
            if not pending and (scene.page != "shop" or not scene.own):
                continue
            if scene.round <= 0:
                continue
            if not pending and (scene.round <= closed or scene.round in stream.combat_rounds):
                if "ignored_closed_round_shop" not in warnings:
                    warnings.append("ignored_closed_round_shop")
                continue
            if not pending and closed and closed not in stream.combat_rounds:
                return result("paused", "missing_battle_transition")
            if scene.round != (closed + 1 if closed else min(round_plans)):
                return result("paused", "unexpected_round")
            round_plan = round_plans.get(scene.round)
            if round_plan is None:
                return result("paused", "round_plan_missing")
            stream.active_round = scene.round
            detail = run_round(chain((frame,), stream), round_plan[len(prefix):], config,
                               ledger, device, send, deadline, recover=bool(pending),
                               sender_stopped=sender_stopped)
            detail["steps"] = prefix + detail["steps"]
            prefix, pending = [], None
            completed.append({"round": scene.round, **detail})
            if detail["status"] != "verified":
                if stream.last and stream.last.board.scene.page == "settlement":
                    return finish(stream.last, interrupted=True)
                return result("paused", detail["reason"])
            closed = scene.round
    except ContextChanged as error:
        return result("paused", str(error))
    return result("paused", "observations_exhausted")
