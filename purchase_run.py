"""Bounded purchase execution driven by ordered observations and an explicit transport."""
import json
import time

from capture_run import CENTERS
from execution import Input, Scene
from lineups import lock_route
from replay import decision_stream


def shop_point(frame, action, index):
    count = len(frame["slots"]) if action == "select" else frame["slot_count"]
    if count not in (4, 5) or not 0 <= index < count:
        raise ValueError("unmapped shop card")
    return CENTERS[-count:][index], 750


def purchase_once(observations, config, ledger, device, send, deadline):
    """Use 1600x900 quick-simulation observations to verify at most one purchase.

    The caller supplies a monotonically ordered, freshly captured observation stream.
    Each frame must carry the current round, shop revision and ownership before it
    can be used for input. The absolute deadline uses time.monotonic().
    """
    if ledger.pending(device):
        return {"status": "pending", "reason": "reconciliation_required"}
    if "layouts" in config or config.get("integrated"):
        raise ValueError("purchase execution requires a shop configuration")
    route = lock_route(config) if "plan" in config else None
    with decision_stream(config, route) as step:
        return _purchase(observations, ledger, device, send, deadline, step)


def _purchase(observations, ledger, device, send, deadline, step):
    receipt = None
    for observation in observations:
        remaining = int((deadline-time.monotonic())*1000)
        if remaining <= 0:
            return {"status": "paused", "reason": "deadline"}
        frame = dict(observation, ready_allowed=False,
                     remaining_ms=min(remaining, observation.get("remaining_ms", remaining)))
        event = step(frame)
        action, reason = event["action"], event["reason"]
        if action in ("pause", "record"):
            return {"status": "paused", "reason": reason}
        if action not in ("select", "confirm", "verified"):
            continue
        view = Scene(frame["game"], frame["id"], frame["round"], frame["page"],
                     "quick16", (1600, 900), frame["own"])
        if action in ("confirm", "verified"):
            previous = ledger.pending(device)
            if previous is None or not ledger.reconcile(device, previous["frame"], view, reason):
                return {"status": "paused", "reason": "input_unverified"}
            if action == "verified":
                return {"status": "verified", "reason": reason}
        if action == "select":
            if ledger.pending(device):
                return {"status": "paused", "reason": "input_unverified"}
            slots = list(frame["slots"])
            card = slots[event["slot"]]
            slots[event["slot"]] = "empty"
            receipt = {"slots": slots, "gold": frame["gold"]-card["cost"],
                       "revision": frame["revision"]}
        point = shop_point(frame, action, event["slot"])
        command = Input(view, action, "tap", point, deadline)
        delivery = ledger.dispatch(device, command, view, send,
                                   receipt=receipt if action == "confirm" else None)
        if delivery != "sent":
            return {"status": "paused", "reason": delivery}
    return {"status": "paused", "reason": "observations_exhausted"}



def recover_payment(observations, ledger, device, *, sender_stopped=False):
    """Verify a recorded payment from two fresh shop observations."""
    pending = ledger.pending(device)
    if not pending or pending["action"] != "confirm" or not pending["receipt"]:
        return False
    receipt = json.loads(pending["receipt"])
    last_frame = pending["frame"]
    matches = 0
    for frame in observations:
        if (frame["game"] != pending["game"] or not frame["own"]
                or frame.get("round") != pending["round"]
                or frame.get("revision") != receipt["revision"]):
            return False
        if frame["id"] <= last_frame:
            return False
        last_frame = frame["id"]
        if frame["page"] != "shop" or frame.get("gold") != receipt["gold"] or frame.get("slots") != receipt["slots"]:
            matches = 0
            continue
        matches += 1
        if matches == 2:
            view = Scene(frame["game"], frame["id"], frame["round"], frame["page"],
                         pending["layout"], (1600, 900), True)
            return ledger.reconcile(device, pending["frame"], view, "paid", sender_stopped=sender_stopped)
    return False
