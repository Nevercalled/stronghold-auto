"""Run one preparation plan through the shared, journaled input interfaces."""
from dataclasses import dataclass
import time

from deployment_run import BoardFrame, deploy_once, prepare_once
from purchase_run import purchase_once


@dataclass(frozen=True)
class RoundFrame:
    board: BoardFrame
    purchase: dict


class ContextChanged(RuntimeError):
    pass


def run_round(observations, plan, purchase_config, ledger, device, send, deadline):
    """Consume one ordered observation stream across purchases, deployments and ready."""
    if not plan or plan[-1]["action"] != "ready" or any(
            step["action"] not in ("purchase", "deploy") for step in plan[:-1]):
        raise ValueError("expected purchase/deploy steps followed by one ready step")
    if ledger.pending(device):
        return {"status": "paused", "reason": "reconciliation_required", "steps": []}

    def checked():
        first = None
        last = -1
        for frame in observations:
            scene = frame.board.scene
            identity = scene.game, scene.round, scene.layout, scene.size
            if first is None:
                first = identity
            if first != identity or scene.own is not True or scene.frame <= last:
                raise ContextChanged("frame identity, ownership or sequence changed")
            if scene.page in ("stop", "disconnected", "permission_lost"):
                raise ContextChanged(scene.page)
            last = scene.frame
            yield frame

    stream = checked()
    completed = []

    def purchase_frames():
        for item in stream:
            scene = item.board.scene
            observed_round = item.purchase.get("round")
            if observed_round not in (None, "unknown", scene.round, str(scene.round)):
                raise ContextChanged("recognized round disagrees with scene")
            yield dict(item.purchase, game=scene.game, round=scene.round, id=scene.frame,
                       page=scene.page, own=scene.own)

    def board_frames():
        for item in stream:
            yield item.board

    for step in plan:
        action = step["action"]
        if time.monotonic() >= deadline:
            return {"status": "paused", "reason": "deadline", "steps": completed}
        try:
            if action == "purchase":
                result = purchase_once(purchase_frames(), dict(purchase_config, targets=[step["unit"]]),
                                       ledger, device, send, deadline)
                status = "verified" if result["status"] == "verified" else result["reason"]
            elif action == "deploy":
                status = deploy_once(board_frames(), step["target"], ledger, device, send, deadline)
            else:
                status = prepare_once(board_frames(), step["requirements"], ledger, device,
                                      send, deadline)
        except ContextChanged as error:
            status = str(error)
        completed.append({"action": action, "result": status})
        if status != "verified":
            return {"status": "paused", "reason": status, "steps": completed}
    return {"status": "verified", "reason": "ready_verified", "steps": completed}
