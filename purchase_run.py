"""Bounded purchase execution driven by ordered observations and an explicit transport."""
from itertools import islice
import json
import time

from execution import Input, Scene
from lineups import lock_route
from replay import decision_stream

CENTERS = (458, 660, 863, 1065, 1268)


def purchase_scene(frame):
    """The quick16 transport only supports the calibrated shop viewport."""
    if (frame.get("layout", "quick16") != "quick16"
            or frame.get("size", (1600, 900)) not in ((1600, 900), [1600, 900])):
        return None
    if (frame["page"] == "shop" and "slot_count" in frame
            and frame["slot_count"] != len(frame.get("slots", []))):
        return None
    return Scene(frame["game"], frame["id"], frame.get("round"), frame["page"],
                 "quick16", (1600, 900), frame["own"])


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
        events = purchase_events(observations, deadline, step)
        return deliver_purchase(events, ledger, device, send, deadline)


def purchase_events(observations, deadline, step):
    for observation in observations:
        remaining = max(0, int((deadline-time.monotonic())*1000))
        frame = dict(observation, ready_allowed=False, economy={},
                     remaining_ms=min(remaining, observation.get("remaining_ms", remaining)))
        yield dict(step(frame), observation=frame)


def deliver_purchase(events, ledger, device, send, deadline, *, receipt=None, sender_stopped=False):
    """Consume a single purchase from the C++ core, streamed or replayed."""
    prior = None
    selection_budget = 2 if receipt else None
    for event in events:
        if time.monotonic() >= deadline:
            return {"status": "paused", "reason": "deadline"}
        frame = event["observation"]
        view = purchase_scene(frame)
        if view is None:
            return {"status": "paused", "reason": "purchase_context"}
        action, reason = event["action"], event["reason"]
        if action in ("pause", "record"):
            return {"status": "paused", "reason": reason}
        if action not in ("select", "confirm", "verified"):
            if selection_budget is not None:
                selection_budget -= 1
                if selection_budget == 0:
                    return {"status": "paused", "reason": "selection_unverified"}
            prior = frame
            continue
        follows = None
        if action in ("confirm", "verified"):
            previous = ledger.pending(device)
            if receipt is None or previous is None:
                return {"status": "paused", "reason": "input_unverified"}
            follows = previous["frame"]
            if action == "verified":
                if not ledger.reconcile(device, follows, view, reason):
                    return {"status": "paused", "reason": "input_unverified"}
                return {"status": "verified", "reason": reason}
        if action == "select":
            if ledger.pending(device):
                return {"status": "paused", "reason": "input_unverified"}
            slots = list(frame["slots"])
            card = slots[event["slot"]]
            slots[event["slot"]] = "empty"
            receipt = {"slots": slots, "gold": frame["gold"]-card["cost"],
                       "revision": frame["revision"]}
        selection_budget = None
        point = shop_point(frame, action, event["slot"])
        command = Input(view, action, "tap", point, deadline)
        delivery = ledger.dispatch(device, command, view, send, follows=follows,
                                   sender_stopped=sender_stopped,
                                   receipt=receipt if action == "confirm" else
                                   {"frames": [prior, frame], "payment": receipt})
        if delivery != "sent":
            return {"status": "paused", "reason": delivery}
    return {"status": "paused", "reason": "observations_exhausted"}


def recover_selection(observations, config, ledger, device, send, deadline, *, sender_stopped=False):
    """Rebuild C++ selection state without replaying the selection tap."""
    pending = ledger.pending(device)
    if not pending or pending["action"] != "select" or not pending["receipt"]:
        return "selection_unverified"
    saved = json.loads(pending["receipt"])
    if not all(saved["frames"]):
        return "selection_unverified"
    route = lock_route(config) if "plan" in config else None
    with decision_stream(config, route) as step:
        first, second = saved["frames"]
        if step(first)["action"] != "wait" or step(second)["action"] != "select":
            return "selection_unverified"
        events = purchase_events(observations, deadline, step)
        result = deliver_purchase(events, ledger, device, send, deadline,
                                  receipt=saved["payment"], sender_stopped=sender_stopped)
        return "verified" if result["status"] == "verified" else result["reason"]


def recover_payment(observations, ledger, device, *, sender_stopped=False):
    """Verify a recorded payment from two fresh shop observations."""
    pending = ledger.pending(device)
    if not pending or pending["action"] != "confirm" or not pending["receipt"]:
        return False
    receipt = json.loads(pending["receipt"])
    last_frame = pending["frame"]
    matches = 0
    for frame in islice(observations, 2):
        view = purchase_scene(frame)
        if (view is None or view.game != pending["game"] or view.own is not True
                or view.round != pending["round"] or view.layout != pending["layout"]
                or view.page not in ("shop", "detail", "unknown")
                or frame.get("slot_count", len(receipt["slots"])) != len(receipt["slots"])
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
            return ledger.reconcile(device, pending["frame"], view, "paid", sender_stopped=sender_stopped)
    return False
