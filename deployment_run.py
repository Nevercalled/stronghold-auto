"""Execute one calibrated deployment with separate drag and facing verification."""
from dataclasses import dataclass
import time

from board16 import LAYOUT, verify_deployment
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


def deploy_once(observations, target, ledger, device, send, deadline):
    """Drive calibrated inputs using fresh observations and a supplied transport."""
    if ledger.pending(device):
        return "reconciliation_required"
    moves = MOVES.get((target["bench_slot"], target["cell"], target["facing"]))
    if moves is None:
        return "unmapped"
    observations = iter(observations)
    first = next(observations, None)
    if first is None:
        return "observations_exhausted"
    before, start = first.board, first.scene
    if (start.page != "shop" or start.size != (1600, 900) or start.layout != LAYOUT or start.own is not True
            or before.get("phase") != "preparation" or before.get("layout") != LAYOUT
            or before["bench"].get(target["bench_slot"]) != target["unit"]
            or before["cells"].get(target["cell"]) != "empty"
            or not before["remaining"] or time.monotonic() >= deadline):
        return "invalid_preparation"

    drag = Input(start, "deployment_drag", "swipe", moves[0], deadline)
    status = ledger.dispatch(device, drag, start, send, receipt=target)
    if status != "sent":
        return status

    last = start.frame
    direction = None
    for frame in observations:
        scene, board = frame.scene, frame.board
        if not consistent(scene, start, last, deadline):
            return "context_changed"
        last = scene.frame
        if scene.page in ("stop", "disconnected", "permission_lost", "battle", "settlement"):
            return "interrupted"
        if direction is None:
            if board.get("phase") != "direction":
                continue
            if (scene.page != "direction" or board.get("layout") != LAYOUT
                    or board.get("unit") != target["unit"] or board.get("cell") != target["cell"]):
                return "wrong_target"
            if not ledger.reconcile(device, start.frame, scene, "direction_selected"):
                return "unverified"
            face = Input(scene, "deployment_face", "swipe", moves[1], deadline)
            status = ledger.dispatch(device, face, scene, send, receipt=target)
            if status != "sent":
                return status
            direction = frame
        elif scene.page == "shop":
            result = verify_deployment(before, direction.board, board, **target)
            if result == "verified":
                return ("verified" if ledger.reconcile(device, direction.scene.frame, scene,
                                                        "formation_verified") else "unverified")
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
            if scene.page in ("ready", "battle", "boss"):
                return ("verified" if ledger.reconcile(device, submitted.frame, scene, "ready")
                        else "unverified")
            continue
        if scene.page in ("ready", "battle", "boss"):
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
