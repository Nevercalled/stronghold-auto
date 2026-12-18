"""Confirm a calibrated 2400×1080 startup page once and observe the transition."""
import argparse
from itertools import chain, islice
import json
from pathlib import Path
import subprocess
import sys
import time

from device import adb_path
from device_preview import preview

SQUAD_LOAD_SECONDS = 25
SQUAD_LOAD_FRAMES = 25
PAGE_TRANSITION_FRAMES = 5

# The alliance overview uses “准备就绪”. The highlighted Amiya page uses “确认选择”.
CONFIRM_POINTS = {"info": ((2170, 987), "strategy"), "amiya": ((2155, 995), "squad"),
                  "squad": ((2170, 987), "shop")}
STARTUP_POINTS = {
    "solo": ((1760, 982), "quick"),
    "quick": ((2187, 990), "info"),
    "info": CONFIRM_POINTS["info"],
    "strategy": ((1072, 367), "amiya"),
    "amiya": CONFIRM_POINTS["amiya"],
    "squad": CONFIRM_POINTS["squad"],
}


def confirm_step(page, observations, tap, *, on_wait=None):
    return observe_step(page, STARTUP_POINTS[page], observations, tap, on_wait=on_wait)


def observe_step(page, action, observations, tap, *, on_wait=None):
    point, expected = action
    frames = iter(observations)
    before = next(frames)
    if before["size"] != (2400, 1080) or before["page"] != page:
        return {"status": "page_mismatch", "before": before}
    if page == "squad" and before.get("purchase", {}).get("can_ready") is not True:
        return {"status": "squad_ready_button_unverified", "before": before}
    started = time.monotonic()
    tap(*point)
    input_ms = round((time.monotonic() - started) * 1000)
    after = []
    reason = "observations_exhausted"
    last_number = before.get("frame")
    loading_reported = False
    tolerated = {page, "unknown"}
    if page == "squad":
        tolerated.add("loading")
    for frame in frames:
        after.append(frame)
        if frame["size"] != before["size"]:
            reason = "viewport_changed"
            break
        number = frame.get("frame")
        if last_number is not None and number is not None and number <= last_number:
            reason = "stale_frame"
            break
        if number is not None:
            last_number = number
        if page == "squad" and time.monotonic() - started >= SQUAD_LOAD_SECONDS:
            reason = "loading_timeout"
            break
        if frame["page"] == expected:
            return {"status": "transition_observed", "before": before, "after": after,
                    "input_ms": input_ms,
                    "transition_ms": round((time.monotonic() - started) * 1000)}
        if frame["page"] not in tolerated:
            reason = "unexpected_page"
            break
        if (page == "squad" and frame["page"] in ("unknown", "loading")
                and on_wait is not None and not loading_reported):
            on_wait(frame)
            loading_reported = True
    return {"status": "transition_unverified", "reason": reason, "before": before,
            "after": after, "input_ms": input_ms}


def run_startup(observations, tap, *, on_wait=None):
    """Advance only through the calibrated personal startup pages, at most one tap per page."""
    frames = iter(observations)
    frame = next(frames, None)
    steps = list(STARTUP_POINTS.items())
    if frame is not None and frame["page"] == "quick":
        steps = steps[1:]
    for page, action in steps:
        if frame is None:
            return
        if not frame.get("frame") or frame["page"] != page:
            yield {"status": "page_mismatch", "expected": page, "before": frame}
            return
        limit = SQUAD_LOAD_FRAMES if page == "squad" else PAGE_TRANSITION_FRAMES
        report = observe_step(page, action, chain((frame,), islice(frames, limit)), tap,
                              on_wait=on_wait)
        yield report
        if report["status"] != "transition_observed":
            return
        frame = report["after"][-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--page", choices=CONFIRM_POINTS)
    mode.add_argument("--sequence", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.serial or args.serial.startswith("-"):
        parser.error("invalid device serial")
    try:
        adb = adb_path()
        device = [adb, "-s", args.serial]
        def check_focus():
            windows = subprocess.check_output(device + ["shell", "dumpsys", "window"], timeout=5)
            if not any(b"mCurrentFocus=" in line and b"com.hypergryph.arknights/" in line
                       for line in windows.splitlines()):
                raise ValueError("游戏不在前台")

        def tap(x, y):
            check_focus()
            subprocess.run(device + ["shell", "input", "tap", str(x), str(y)],
                           check=True, timeout=5)

        def on_wait(frame):
            print(json.dumps({"status": "waiting_for_shop", "frame": frame}, ensure_ascii=False),
                  file=sys.stderr, flush=True)

        check_focus()
        if args.output is not None:
            args.output.mkdir()
        if args.sequence:
            count = 1 + PAGE_TRANSITION_FRAMES * (len(STARTUP_POINTS) - 1) + SQUAD_LOAD_FRAMES
        else:
            count = 1 + (SQUAD_LOAD_FRAMES if args.page == "squad" else PAGE_TRANSITION_FRAMES)
        frames = preview(args.serial, count, adb=adb, output=args.output)
        if args.sequence:
            reports = run_startup(frames, tap, on_wait=on_wait)
        else:
            reports = [confirm_step(args.page, frames, tap, on_wait=on_wait)]
        for report in reports:
            print(json.dumps(report, ensure_ascii=False), flush=True)
            if report["status"] != "transition_observed":
                raise SystemExit(1)
    except (ValueError, OSError, StopIteration, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
