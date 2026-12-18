"""Run one preparation plan through the shared, journaled input interfaces."""
from dataclasses import dataclass
from itertools import chain
import time

from board16 import LAYOUT
from deployment_run import BoardFrame, can_deploy, deploy_once, prepare_once, recover_board
from purchase_run import purchase_once, recover_payment, recover_selection


@dataclass(frozen=True)
class RoundFrame:
    board: BoardFrame
    purchase: dict

    def matches_scene(self):
        scene = self.board.scene
        fields = dict(game=scene.game, id=scene.frame, page=scene.page, own=scene.own)
        return all(self.purchase.get(key, value) == value for key, value in fields.items())


class ContextChanged(RuntimeError):
    pass


def run_round(observations, plan, purchase_config, ledger, device, send, deadline, *,
              recover=False, sender_stopped=False):
    """Consume one ordered observation stream across purchases, deployments and ready."""
    if not plan or plan[-1]["action"] != "ready" or any(
            step["action"] not in ("purchase", "deploy") for step in plan[:-1]):
        raise ValueError("expected purchase/deploy steps followed by one ready step")
    pending = ledger.pending(device)
    if pending and not recover:
        return {"status": "paused", "reason": "reconciliation_required", "steps": []}

    latest = None

    def checked():
        nonlocal latest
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
            latest = frame
            yield frame

    stream = checked()
    completed = []

    def purchase_frames():
        for item in stream:
            scene = item.board.scene
            context = dict(game=scene.game, id=scene.frame, page=scene.page, own=scene.own)
            if (scene.layout != LAYOUT or scene.size != (1600, 900)
                    or not item.matches_scene()
                    or (item.board.gold is not None and item.purchase.get("gold") not in
                        (None, "unknown", item.board.gold))):
                raise ContextChanged("purchase_context")
            observed_round = item.purchase.get("round")
            if observed_round not in (None, "unknown", scene.round, str(scene.round)):
                raise ContextChanged("recognized round disagrees with scene")
            yield dict(item.purchase, round=scene.round, **context)

    def board_frames():
        for item in stream:
            yield item.board

    for step in plan:
        action = step["action"]
        if time.monotonic() >= deadline:
            return {"status": "paused", "reason": "deadline", "steps": completed}
        try:
            if pending:
                if action == "purchase" and pending["action"] == "confirm":
                    paid = recover_payment(purchase_frames(), ledger, device, sender_stopped=sender_stopped)
                    status = "verified" if paid else "payment_unverified"
                elif action == "purchase" and pending["action"] == "select":
                    status = recover_selection(purchase_frames(), dict(purchase_config, targets=[step["unit"]]),
                                               ledger, device, send, deadline, sender_stopped=sender_stopped)
                else:
                    status = recover_board(board_frames(), ledger, device, send, deadline,
                                           sender_stopped=sender_stopped)
                pending = None
            elif action == "purchase":
                result = purchase_once(purchase_frames(), dict(purchase_config, targets=[step["unit"]]),
                                       ledger, device, send, deadline)
                status = "verified" if result["status"] == "verified" else result["reason"]
            elif action == "deploy":
                target = step["target"]
                frames = board_frames()
                if (latest is not None and completed and completed[-1]["action"] == "purchase"
                        and can_deploy(latest.board, target)):
                    frames = chain((latest.board,), frames)
                status = deploy_once(frames, target, ledger, device, send, deadline)
            else:
                status = prepare_once(board_frames(), step["requirements"], ledger, device,
                                      send, deadline)
        except ContextChanged as error:
            status = str(error)
        completed.append({"action": action, "result": status})
        if status != "verified":
            return {"status": "paused", "reason": status, "steps": completed}
    return {"status": "verified", "reason": "ready_verified", "steps": completed}
