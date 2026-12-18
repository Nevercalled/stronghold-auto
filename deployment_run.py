"""Execute one calibrated deployment with separate drag and facing verification."""
from __future__ import annotations

from dataclasses import dataclass
import json
import time

from board16 import LAYOUT, verify_deployment
import board20
from execution import Input, Scene

# Recorded before/after camera positions for the two calibrated moves.
MOVES = {
    ("8", "r2c2", "east"): ((1150, 579, 670, 440, 640), (695, 350, 955, 350, 640)),
    ("7", "r3c1", "east"): ((1050, 580, 577, 510, 640), (590, 455, 880, 455, 640)),
}


@dataclass(frozen=True)
class BoardFrame:
    scene: Scene
    board: dict
    gold: int | None = None


def consistent(current, original, last, deadline):
    return (time.monotonic() < deadline and current.game == original.game
            and current.round == original.round and current.layout == original.layout
            and current.size == original.size and current.own is True and current.frame > last)


def deployment_move(scene, target):
    if scene.layout == LAYOUT and scene.size == (1600, 900):
        moves = MOVES
    elif scene.layout == board20.LAYOUT and scene.size == board20.SIZE:
        moves = board20.MOVES
    else:
        return None
    return moves.get((target["bench_slot"], target["cell"], target["facing"]))


def can_deploy(frame, target):
    scene, board = frame.scene, frame.board
    return (scene.page == "shop" and scene.own is True
            and deployment_move(scene, target) is not None
            and board.get("phase") == "preparation" and board.get("layout") == scene.layout
            and board.get("bench", {}).get(target["bench_slot"]) == target["unit"]
            and board.get("cells", {}).get(target["cell"]) == "empty"
            and bool(board.get("remaining")))


def deploy_once(observations, target, ledger, device, send, deadline):
    """Drive calibrated inputs using fresh observations and a supplied transport."""
    if ledger.pending(device):
        return "reconciliation_required"
    observations = iter(observations)
    first = next(observations, None)
    if first is None:
        return "observations_exhausted"
    before, start = first.board, first.scene
    moves = deployment_move(start, target)
    if moves is None:
        return "unmapped"
    if not can_deploy(first, target) or time.monotonic() >= deadline:
        return "invalid_preparation"

    drag = Input(start, "deployment_drag", "swipe", moves[0], deadline)
    receipt = {"target": target, "before": before}
    status = ledger.dispatch(device, drag, start, send, receipt=receipt)
    if status != "sent":
        return status

    return _finish_deployment(observations, receipt, start, ledger, device, send, deadline)


def _finish_deployment(observations, receipt, start, ledger, device, send, deadline,
                       *, recovering=False, sender_stopped=False):
    before, target = receipt["before"], receipt["target"]
    moves = deployment_move(start, target)
    if moves is None:
        return "unmapped"
    last = start.frame
    matches = 0
    direction = receipt.get("direction")
    source = start.frame
    for frame in observations:
        scene, board = frame.scene, frame.board
        if not consistent(scene, start, last, deadline):
            return "context_changed"
        last = scene.frame
        if scene.page in ("stop", "disconnected", "permission_lost", "battle", "defense", "boss", "ready", "settlement"):
            return "interrupted"
        if direction is None:
            if not recovering and board.get("phase") != "direction":
                continue
            if (scene.page != "direction" or board.get("phase") != "direction"
                    or board.get("layout") != start.layout
                    or board.get("unit") != target["unit"] or board.get("cell") != target["cell"]):
                return "wrong_target"
            matches += 1
            if recovering and matches < 2:
                continue
            face = Input(scene, "deployment_face", "swipe", moves[1], deadline)
            status = ledger.dispatch(device, face, scene, send, follows=start.frame,
                                     sender_stopped=sender_stopped, receipt=dict(receipt, direction=board))
            if status != "sent":
                return status
            direction, source = board, scene.frame
            recovering = False
        elif scene.page == "shop":
            if any(key not in board for key in ("remaining", "bench", "cells", "facings")):
                return "unverified"
            result = verify_deployment(before, direction, board, **target, layout=start.layout)
            if result == "verified":
                matches += 1
                if recovering and matches < 2:
                    continue
                return ("verified" if ledger.reconcile(device, source, scene, "formation_verified",
                                                        sender_stopped=sender_stopped) else "unverified")
            if recovering:
                return "unverified"
        elif recovering:
            return "interrupted"
    return "observations_exhausted"


def recover_board(observations, ledger, device, send, deadline, *, sender_stopped=False):
    """Reconcile a pending board input. Only an outstanding facing may be sent."""
    pending = ledger.pending(device)
    if not pending or not pending["receipt"] or pending["layout"] not in (LAYOUT, board20.LAYOUT):
        return "unverified"
    receipt = json.loads(pending["receipt"])
    layout = pending["layout"]
    size = board20.SIZE if layout == board20.LAYOUT else (1600, 900)
    start = Scene(pending["game"], pending["frame"], pending["round"], "shop", layout, size, True)
    action = pending["action"]
    if action in ("deployment_drag", "deployment_face"):
        if not {"target", "before"} <= receipt.keys():
            return "unverified"
        if (action == "deployment_face") != ("direction" in receipt):
            return "unverified"
        return _finish_deployment(observations, receipt, start, ledger, device, send, deadline,
                                  recovering=True, sender_stopped=sender_stopped)
    if layout != LAYOUT or action != "ready" or not receipt.get("formation"):
        return "unverified"
    last = start.frame
    for frame in observations:
        scene = frame.scene
        if not consistent(scene, start, last, deadline):
            return "context_changed"
        if scene.page not in ("ready", "battle", "boss", "defense"):
            return "interrupted"
        if last != start.frame:
            return ("verified" if ledger.reconcile(device, start.frame, scene, "ready",
                                                    sender_stopped=sender_stopped) else "unverified")
        last = scene.frame
    return "observations_exhausted"


def prepare_once(observations, requirements, ledger, device, send, deadline):
    """Prepare on the calibrated map after two matching observations with zero gold."""
    if not requirements or any(not isinstance(value, (list, tuple)) or len(value) != 2
                               or not all(isinstance(item, str) and item for item in value)
                               for value in requirements.values()):
        raise ValueError("expected a unit and facing for every required cell")
    requirements = {cell: tuple(value) for cell, value in requirements.items()}
    if ledger.pending(device):
        return "reconciliation_required"
    first = None
    submitted = None
    last = -1
    identity = None
    for frame in observations:
        scene, board = frame.scene, frame.board
        if identity is None:
            identity = scene
        if not consistent(scene, identity, last, deadline):
            return "context_changed"
        last = scene.frame
        if scene.page in ("stop", "disconnected", "permission_lost", "settlement"):
            return "interrupted"
        if submitted:
            if scene.page == "ready_warning":
                return "funds_warning"
            if scene.page in ("ready", "battle", "boss", "defense"):
                return ("verified" if ledger.reconcile(device, submitted.frame, scene, "ready")
                        else "unverified")
            continue
        if scene.page in ("ready", "battle", "boss", "defense"):
            return "already_started"
        if (scene.page != "shop" or scene.layout != LAYOUT or scene.size != (1600, 900)
                or board.get("phase") != "preparation" or frame.gold != 0):
            first = None
            continue
        evidence = [(cell, board["cells"].get(cell), board["facings"].get(cell))
                    for cell in requirements]
        if not all((unit, facing) == requirements[cell] for cell, unit, facing in evidence):
            first = None
            continue
        if first != evidence:
            first = evidence
            continue
        command = Input(scene, "ready", "tap", (1488, 143), deadline)
        status = ledger.dispatch(device, command, scene, send, receipt={"formation": evidence})
        if status != "sent":
            return status
        submitted = scene
    return "observations_exhausted"
