"""Batch build, unit tests and replay without an Android connection."""
from pathlib import Path
from datetime import datetime
from collections import Counter
import csv
import json
import os
import subprocess
import sys

from combat import observe_combat
from lineups import review_boss_swap
from board16 import replay_placements
from replay import ROOT, replay
from round_evidence import replay_round


def run(*args):
    subprocess.run(args, check=True, cwd=ROOT)


def main():
    os.chdir(ROOT)
    build = ROOT / "build"
    tools = build / "tools"
    if os.name == "nt" and (tools / "cmake/data/bin/cmake.exe").exists():
        os.environ["PATH"] = os.pathsep.join(map(str, (
            tools / "cmake/data/bin", tools / "bin", os.environ["PATH"])))
        os.environ["ZIG_GLOBAL_CACHE_DIR"] = str(build / "zig-cache")
    py = sys.executable
    if not (build / "CMakeCache.txt").exists():
        run("cmake", "-S", ".", "-B", "build")
    run("cmake", "--build", "build", "--config", "Release")
    subprocess.run(["ctest", "-C", "Release", "--output-on-failure"], cwd=build, check=True)
    run(py, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests")
    report = build / "reports" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    report.mkdir(parents=True)
    run(py, "-X", "utf8", "replay.py", "samples/phone-purchase.json", report / "phone-purchase.jsonl")
    run(py, "-X", "utf8", "replay.py", "samples/rounds.json", report / "synthetic.jsonl")
    run(py, "-X", "utf8", "replay.py", "samples/formation.json", report / "formation.jsonl")
    run(py, "-X", "utf8", "replay.py", "samples/integrated.json", report / "integrated.jsonl")
    checkpoint = report / "interrupted-payment.jsonl"
    resumed = report / "resumed-payment.jsonl"
    run(py, "-X", "utf8", "replay.py", "samples/integrated.json",
        checkpoint, "--stop-after", "3")
    run(py, "-X", "utf8", "replay.py", "samples/integrated.json",
        resumed, "--resume-from", checkpoint)
    run(py, "-X", "utf8", "replay.py", "samples/growth.json", report / "growth.jsonl")
    positioning = report / "positioning.jsonl"
    run(py, "-X", "utf8", "replay.py", "samples/positioning.json", positioning)
    moves = [json.loads(line) for line in positioning.read_text(encoding="utf8").splitlines()]
    if [(m["action"], m.get("unit")) for m in moves if m["action"] != "wait"] != [
            ("turn", "medic"), ("verified", None), ("turn", "carry"), ("verified", None),
            ("ready", None), ("swap", "boss-dps"), ("verified", None), ("ready", None)]:
        raise RuntimeError("unexpected positioning replay")
    economy = report / "economy.jsonl"
    run(py, "-X", "utf8", "replay.py", "samples/economy.json", economy)
    actions = [json.loads(line)["action"] for line in economy.read_text(encoding="utf8").splitlines()]
    if actions != ["wait", "refresh", "verified", "wait", "upgrade", "verified",
                   "wait", "freeze", "verified"]:
        raise RuntimeError(f"unexpected economy replay {actions}")
    case = json.loads(Path("samples/strategy.json").read_text(encoding="utf8"))
    comparisons = []
    for preference in ("clear", "balanced", "growth"):
        case["config"]["preference"] = preference
        event = list(replay(case))[-1]
        choice = event["observation"]["slots"][event["slot"]]
        comparisons.append({
            "source": case["source"], "preference": preference, "route": event["route"],
            "target": event["target"], "cost": choice["cost"],
            "remaining": event["observation"]["gold"] - choice["cost"],
            "forecast": choice["forecast"],
        })
    (report / "strategy.json").write_text(
        json.dumps(comparisons, ensure_ascii=False, indent=2), encoding="utf8")
    swaps = json.loads(Path("samples/boss-swaps.json").read_text(encoding="utf8"))
    reviews = []
    for case in swaps["cases"]:
        result = review_boss_swap(**case["input"])
        if result["status"] != case["expected"]:
            raise RuntimeError(f"unexpected boss swap decision for {case['name']}")
        reviews.append(dict(source=swaps["source"], name=case["name"], **result))
    (report / "boss-swaps.json").write_text(
        json.dumps(reviews, ensure_ascii=False, indent=2), encoding="utf8")
    missing_captures = {}

    def available(case, names):
        missing = sorted({name for name in names if not (Path("captures") / name).is_file()})
        if missing:
            missing_captures[case] = missing
        return not missing

    capture_manifest = Path("samples/capture-purchase.json")
    items = json.loads(capture_manifest.read_text(encoding="utf8"))["frames"]
    if available("capture-purchase", (item["file"] for item in items)):
        run(py, "-X", "utf8", "capture_run.py", capture_manifest, "captures",
            report / "capture-purchase.jsonl", "--simulate-delivery",
            report / "capture-purchase.sqlite")
    cases = json.loads(Path("samples/board-placements.json").read_text(encoding="utf8"))
    if available("board-placements", (case[key] for case in cases
                                      for key in ("before", "selection", "after"))):
        placements = replay_placements(cases, Path("captures"))
        if any(item["result"] != item["case"]["expected"] for item in placements):
            raise RuntimeError("unexpected recorded deployment outcome")
        (report / "board-placements.json").write_text(
            json.dumps(placements, ensure_ascii=False, indent=2), encoding="utf8")
    round_steps = json.loads(Path("samples/capture-round.json").read_text(encoding="utf8"))
    if available("capture-round", (file for step in round_steps for file in step["frames"])):
        captured_round = replay_round(round_steps, Path("captures"))
        (report / "capture-round.json").write_text(
            json.dumps(captured_round, ensure_ascii=False, indent=2), encoding="utf8")
    round_fixture = Path("samples/round-execution.json")
    captured = json.loads(round_fixture.read_text(encoding="utf8"))["frames"]
    if available("round-execution", (frame["file"] for frame in captured)):
        run(py, "-X", "utf8", "simulate_round.py", round_fixture, "captures",
            report / "round-execution.sqlite", report / "round-execution.json")
        run(py, "-X", "utf8", "simulate_match.py", "samples/match-execution.json", "captures",
            report / "match-execution.sqlite", report / "match-execution.json",
            "--first-round", round_fixture)
    run(py, "-X", "utf8", "simulate_match.py", "samples/match-execution.json", "captures",
        report / "synthetic-match.sqlite", report / "synthetic-match.json")
    run(py, "-X", "utf8", "simulate_match.py", "samples/match-execution.json", "captures",
        report / "resumed-match.sqlite", report / "resumed-match.json", "--restart-after", "5")
    uninterrupted, resumed_match = [json.loads((report / name).read_text(encoding="utf8"))
                                   for name in ("synthetic-match.json", "resumed-match.json")]
    for field in ("commands", "rounds", "settlement"):
        if uninterrupted[field] != resumed_match[field]:
            raise RuntimeError(f"match restart changed {field}")
    summary = {"source": "local", "captures": 0, "pages": {}, "review": []}
    summary["missing_captures"] = missing_captures
    if any(Path("captures").glob("*.png")):
        with Path("samples/frames.csv").open(encoding="utf8", newline="") as manifest:
            labels = {row["file"]: row["page"] for row in csv.DictReader(manifest)}
        comparison = Counter()
        output = report / "captures.jsonl"
        run(py, "-X", "utf8", "replay.py", "captures", output)
        pages = Counter()
        for line in output.read_text(encoding="utf8").splitlines():
            event = json.loads(line)
            state = event["observation"]
            pages[state["page"]] += 1
            missing = [k for k, v in state.items() if v == "unknown"]
            missing += [f"slot {i}" for i, v in enumerate(state.get("slots", [])) if v == "unknown"]
            expected = labels.get(event["file"])
            if expected is not None:
                if state["page"] == "unknown":
                    comparison["unknown"] += 1
                elif state["page"] == expected:
                    comparison["matched"] += 1
                else:
                    comparison["mismatched"] += 1
                    missing.append(f"expected {expected}, observed {state['page']}")
            if missing:
                summary["review"].append({"file": event["file"], "fields": missing})
        summary.update(captures=sum(pages.values()), pages=pages, labeled_pages=comparison)
    cache = build / "research/external"
    run(py, "samples/verify.py", "--only", "external", "--allow-missing-external")
    combat_rows = []
    summary["missing_external"] = []
    with Path("samples/external.csv").open(encoding="utf8", newline="") as manifest:
        for row in csv.DictReader(manifest):
            if row["scope"] not in ("full", "region"):
                continue
            path = cache / row["file"]
            if not path.is_file():
                summary["missing_external"].append(row["id"])
                continue
            combat_rows.append({"id": row["id"], "scope": row["scope"], "label": row["page"],
                                **observe_combat(path, row["scope"])})
    (report / "external-combat.json").write_text(
        json.dumps(combat_rows, ensure_ascii=False, indent=2), encoding="utf8")
    (report / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(report, "review", len(summary["review"]))


if __name__ == "__main__":
    main()
