"""Run the round orchestrator against a labeled, mixed screenshot fixture."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import time

from board16 import LAYOUT, observe_board
from capture_run import observed_purchase
from deployment_run import BoardFrame
from execution import InputLedger, Scene
from round_run import RoundFrame, run_round


def fixture_frames(fixture, folder):
    if fixture.get("source") != "mixed_replay":
        raise ValueError("this runner expects a labeled replay fixture")
    cache = {}
    seen = set()
    for index, row in enumerate(fixture["frames"], 1):
        name = row["file"]
        if Path(name).name != name or Path(name).suffix.lower() != ".png":
            raise ValueError("expected a screenshot filename")
        overlay = row.get("overlay")
        if overlay not in (None, "repeat", "coin", "ready_east"):
            raise ValueError("unknown synthetic overlay")
        if name in seen and not overlay:
            raise ValueError("repeated screenshot needs a synthetic label")
        seen.add(name)
        if name not in cache:
            path = folder / name
            cache[name] = observed_purchase(path), observe_board(path)
        purchase, board = deepcopy(cache[name])
        if overlay == "coin":
            # At zero gold this unrelated slot is unreadable in the archived frame.
            purchase["slots"][0] = {"name": "coin", "cost": 1}
        if overlay == "ready_east":
            board["facings"]["r3c1"] = "east"
        page = "direction" if board["phase"] == "direction" else purchase["page"]
        gold = purchase.get("gold")
        gold = int(gold) if gold not in (None, "unknown") else None
        if gold is None:
            purchase.pop("gold", None)
        else:
            purchase["gold"] = gold
        purchase.update(revision=row["revision"], remaining_ms=6000)
        scene = Scene(fixture["name"], index, 1, page, LAYOUT, (1600, 900), True)
        yield RoundFrame(BoardFrame(scene, board, gold), purchase)


def simulate(fixture, folder, database):
    with database.open("xb"):
        pass
    ledger = InputLedger(database)
    commands = []

    def send(device, gesture, coords):
        commands.append({"gesture": gesture, "coordinates": coords})

    result = run_round(fixture_frames(fixture, folder), fixture["plan"], fixture["config"],
                       ledger, "simulation", send, time.monotonic()+30)
    return {**result, "source": fixture["source"], "commands": commands,
            "synthetic_frames": [i for i, row in enumerate(fixture["frames"], 1)
                                 if row.get("overlay")],
            "pending": ledger.pending("simulation")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.report.exists() or args.report.resolve() == args.database.resolve():
        parser.error("report must be a new file distinct from the database")
    fixture = json.loads(args.manifest.read_text(encoding="utf8"))
    result = simulate(fixture, args.captures, args.database)
    with args.report.open("x", encoding="utf8") as stream:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=stream)
    print(result["status"], result["reason"], len(result["commands"]))
    if result["status"] != "verified":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
