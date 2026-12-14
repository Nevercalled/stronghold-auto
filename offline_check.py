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
    run(py, "-X", "utf8", "replay.py", "samples/rounds.json", report / "synthetic.jsonl")
    run(py, "-X", "utf8", "replay.py", "samples/formation.json", report / "formation.jsonl")
    run(py, "-X", "utf8", "replay.py", "samples/integrated.json", report / "integrated.jsonl")
    checkpoint = report / "interrupted-payment.jsonl"
    resumed = report / "resumed-payment.jsonl"
    run(py, "-X", "utf8", "replay.py", "samples/integrated.json",
        checkpoint, "--stop-after", "3")
    run(py, "-X", "utf8", "replay.py", "samples/integrated.json",
        resumed, "--resume-from", checkpoint)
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
    capture_manifest = Path("samples/capture-purchase.json")
    items = json.loads(capture_manifest.read_text(encoding="utf8"))["frames"]
    if all((Path("captures") / item["file"]).is_file() for item in items):
        run(py, "-X", "utf8", "capture_run.py", capture_manifest, "captures",
            report / "capture-purchase.jsonl", "--simulate-delivery",
            report / "capture-purchase.sqlite")
    cases = json.loads(Path("samples/board-placements.json").read_text(encoding="utf8"))
    if all((Path("captures") / case[key]).is_file() for case in cases
           for key in ("before", "selection", "after")):
        placements = replay_placements(cases, Path("captures"))
        if any(item["result"] != item["case"]["expected"] for item in placements):
            raise RuntimeError("unexpected recorded deployment outcome")
        (report / "board-placements.json").write_text(
            json.dumps(placements, ensure_ascii=False, indent=2), encoding="utf8")
    round_steps = json.loads(Path("samples/capture-round.json").read_text(encoding="utf8"))
    if all((Path("captures") / file).is_file() for step in round_steps for file in step["frames"]):
        captured_round = replay_round(round_steps, Path("captures"))
        (report / "capture-round.json").write_text(
            json.dumps(captured_round, ensure_ascii=False, indent=2), encoding="utf8")
    round_fixture = Path("samples/round-execution.json")
    captured = json.loads(round_fixture.read_text(encoding="utf8"))["frames"]
    if all((Path("captures") / frame["file"]).is_file() for frame in captured):
        run(py, "-X", "utf8", "simulate_round.py", round_fixture, "captures",
            report / "round-execution.sqlite", report / "round-execution.json")
        run(py, "-X", "utf8", "simulate_match.py", "samples/match-execution.json", "captures",
            report / "match-execution.sqlite", report / "match-execution.json",
            "--first-round", round_fixture)
    run(py, "-X", "utf8", "simulate_match.py", "samples/match-execution.json", "captures",
        report / "synthetic-match.sqlite", report / "synthetic-match.json")
    summary = {"source": "local", "captures": 0, "pages": {}, "review": []}
    if any(Path("captures").glob("*.png")):
        output = report / "captures.jsonl"
        run(py, "-X", "utf8", "replay.py", "captures", output)
        pages = Counter()
        for line in output.read_text(encoding="utf8").splitlines():
            event = json.loads(line)
            state = event["observation"]
            pages[state["page"]] += 1
            missing = [k for k, v in state.items() if v == "unknown"]
            missing += [f"slot {i}" for i, v in enumerate(state.get("slots", [])) if v == "unknown"]
            if missing:
                summary["review"].append({"file": event["file"], "fields": missing})
        summary.update(captures=sum(pages.values()), pages=pages)
    if (build / "research/external").is_dir():
        run(py, "samples/verify.py", "--only", "external")
        with Path("samples/external.csv").open(encoding="utf8", newline="") as manifest:
            combat_rows = [
                {"id": row["id"], "scope": row["scope"], "label": row["page"],
                 **observe_combat(build / "research/external" / row["file"], row["scope"])}
                for row in csv.DictReader(manifest) if row["scope"] in ("full", "region")
            ]
        (report / "external-combat.json").write_text(
            json.dumps(combat_rows, ensure_ascii=False, indent=2), encoding="utf8")
    (report / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf8")
    print(report, "review", len(summary["review"]))


if __name__ == "__main__":
    main()
