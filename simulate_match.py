"""Run a multi-round fixture with simulated input and a persistent ledger."""
import argparse
from itertools import islice
import json
from pathlib import Path
import time

from deployment_run import BoardFrame
from execution import InputLedger, Scene
from match_run import run_match
from round_run import RoundFrame
from simulate_round import fixture_frames

LAYOUT = "quick-desert-1600x900"


def match_frames(fixture, capture_folder, first_round=None):
    index = 0
    if first_round is not None:
        copied = dict(first_round, name=fixture["game"])
        for frame in fixture_frames(copied, capture_folder):
            index = frame.board.scene.frame
            yield frame
    for row in fixture["frames"]:
        if first_round is not None and row.get("replace_with_recorded") is True:
            continue
        index += 1
        scene = Scene(fixture["game"], index, row["round"], row["page"],
                      LAYOUT, (1600, 900), row.get("own", True))
        board = row.get("board", {})
        if row.get("formation") == "ready":
            formation = fixture["requirements"]
            board = {"phase": "preparation", "layout": LAYOUT,
                     "cells": {cell: value[0] for cell, value in formation.items()},
                     "facings": {cell: value[1] for cell, value in formation.items()}}
        yield RoundFrame(BoardFrame(scene, board, row.get("gold")), row.get("result_frame", {}))


def simulate(fixture, capture_folder, database, first_round=None, restart_after=None):
    with database.open("xb"):
        pass
    ledger = InputLedger(database)
    commands = []

    def send(device, gesture, coords):
        commands.append({"gesture": gesture, "coordinates": coords})

    plans = {int(r): plan for r, plan in fixture["plans"].items()}
    if first_round is not None:
        plans[1] = first_round["plan"]
    frames = match_frames(fixture, capture_folder, first_round)
    def execute(source, resume_game=None):
        return run_match(source, plans, fixture["config"], ledger, "simulation", send,
                         time.monotonic()+30, core=fixture.get("core", ()), resume_game=resume_game)

    if restart_after is None:
        result = execute(frames)
    else:
        interrupted = execute(islice(frames, restart_after))
        if interrupted["reason"] != "observations_exhausted":
            raise ValueError("restart must follow an interrupted observation stream")
        ledger = InputLedger(database)
        result = execute(frames, fixture["game"])
        result["restart_after"] = restart_after
        result["prior_phases"] = interrupted["phases"]
    return {**result, "source": "mixed_replay" if first_round else "synthetic",
            "commands": commands}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--first-round", type=Path)
    parser.add_argument("--restart-after", type=int, help="reopen the ledger after N frames")
    args = parser.parse_args()
    if args.restart_after is not None and args.restart_after < 1:
        parser.error("restart frame must be positive")
    if args.report.exists() or args.report.resolve() == args.database.resolve():
        parser.error("report must be a new file distinct from the database")
    fixture = json.loads(args.manifest.read_text(encoding="utf8"))
    first_round = (json.loads(args.first_round.read_text(encoding="utf8"))
                   if args.first_round else None)
    outcome = simulate(fixture, args.captures, args.database, first_round, args.restart_after)
    with args.report.open("x", encoding="utf8") as stream:
        print(json.dumps(outcome, ensure_ascii=False, indent=2), file=stream)
    print(outcome["status"], outcome["reason"], "rounds", len(outcome["rounds"]),
          "inputs", len(outcome["commands"]))
    if outcome["status"] != "finished":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
