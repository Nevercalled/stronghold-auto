"""Read captured frames and dry-run the purchase core with explicit scene metadata."""
import argparse
import json
import time
from pathlib import Path

from PIL import Image

from execution import Input, InputLedger, Scene
from quick16 import REF, classify, observe
from replay import replay
from vision import match

TEMPLATES = json.loads(Path(__file__).with_name("purchase16.json").read_text(encoding="utf8"))
CENTERS = (458, 660, 863, 1065, 1268)


def match_box(frame, box, refs):
    return match(frame, {name: [box] for name in refs},
                 {name: [values] for name, values in refs.items()})


def price(frame, x):
    value = match_box(frame, (x+34, 649, x+54, 673), TEMPLATES["prices"])
    return int(value) if value != "unknown" else None


def observed_purchase(path):
    state = observe(path)
    if state["page"] not in ("shop", "detail"):
        return state
    with Image.open(path) as image:
        frame = image.convert("L")
    if state["page"] == "shop":
        slots = []
        for x, name in zip(CENTERS[-len(state["slots"]):], state["slots"]):
            cost = price(frame, x) if name not in ("unknown", "empty") else None
            slots.append("empty" if name == "empty" else
                         {"name": name, "cost": cost} if cost is not None else None)
        state["slots"] = slots
        return state
    layout = classify(frame, REF["layout"]).removesuffix("dim")
    name = match_box(frame, (20, 229, 91, 262), TEMPLATES["details"])
    if name == "unknown" or layout not in ("4", "5"):
        return {"page": "unknown"}
    found = []
    for index, x in enumerate(CENTERS[-int(layout):]):
        badge = match_box(frame, (x-53, 837, x+60, 874), {"confirm": TEMPLATES["confirm"]})
        cost = price(frame, x)
        if badge == "confirm" and cost is not None:
            found.append({"name": name, "cost": cost, "slot": index})
    if len(found) != 1:
        return {"page": "unknown"}
    mask = frame.point(lambda p: 255 if p > 145 else 0)
    return {"page": "detail", "detail": found[0], "slot_count": int(layout), "round": classify(frame, REF["round"]),
            "gold": classify(mask, REF["gold"])}


def capture_case(manifest, folder):
    """Only explicit annotations supply game identity, ownership and time budget."""
    frames = []
    seen = set()
    for i, item in enumerate(manifest["frames"], 1):
        name = item["file"]
        if Path(name).name != name or name in seen or Path(name).suffix.lower() != ".png":
            raise ValueError("expected distinct screenshot file names")
        seen.add(name)
        state = observed_purchase(folder / name)
        frame = {**state, "id": i, "game": manifest["game"], "own": item["own"],
                 "revision": item["revision"], "remaining_ms": item["remaining_ms"],
                 "file": name}
        if state.get("round", "unknown") != "unknown":
            frame["round"] = int(state["round"])
        else:
            frame.pop("round", None)
            if state["page"] in ("shop", "detail"):
                frame["page"] = "unknown"
        if state.get("gold", "unknown") != "unknown":
            frame["gold"] = int(state["gold"])
        else:
            frame.pop("gold", None)
        frames.append(frame)
    return {"source": "annotated", "config": manifest["config"], "frames": frames}


def simulate_delivery(events, ledger_path):
    """Exercise physical coordinates and durable delivery without a device."""
    from purchase_run import shop_point
    if ledger_path.exists():
        raise FileExistsError(ledger_path)
    # Reserve a new database before opening it, including for concurrent runs.
    with ledger_path.open("xb"):
        pass
    ledger = InputLedger(ledger_path)
    device = "recorded-captures"
    commands = []

    def send(serial, gesture, coords):
        commands.append({"device": serial, "gesture": gesture, "coordinates": coords})

    delivered = []
    for event in events:
        action = event["action"]
        frame = event["observation"]
        if action not in ("select", "confirm", "verified"):
            continue
        view = Scene(frame["game"], frame["id"], frame["round"], frame["page"],
                     "quick16", (1600, 900), frame["own"])
        pending = ledger.pending(device)
        if action in ("confirm", "verified"):
            if pending is None or not ledger.reconcile(device, pending["frame"], view, event["reason"]):
                raise RuntimeError("recorded observation could not verify the pending input")
        if action in ("select", "confirm"):
            point = shop_point(frame, action, event["slot"])
            command = Input(view, action, "tap", point, time.monotonic()+5)
            status = ledger.dispatch(device, command, view, send)
            if status != "sent":
                raise RuntimeError(f"simulated input ended with {status}")
            delivered.append({**commands[-1], "action": action, "frame": view.frame})
    return {"inputs": delivered, "pending": ledger.pending(device)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--simulate-delivery", type=Path, metavar="NEW_DB")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf8"))
    events = list(replay(capture_case(manifest, args.captures)))
    if args.output.exists():
        raise FileExistsError(args.output)
    if args.simulate_delivery and args.output.resolve() == args.simulate_delivery.resolve():
        parser.error("output and simulated database must be different files")
    summary = simulate_delivery(events, args.simulate_delivery) if args.simulate_delivery else None
    with args.output.open("x", encoding="utf8") as stream:
        for event in events:
            print(json.dumps(event, ensure_ascii=False), file=stream)
    print("frames", len(events), "verified", sum(e["action"] == "verified" for e in events))
    if summary is not None:
        print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
