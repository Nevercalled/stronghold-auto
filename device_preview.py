"""Read-only device capture and recognition for concentrated integration testing."""
import argparse
from io import BytesIO
import json
import subprocess
import time

from board16 import observe_board
from capture_run import observed_purchase
from device import adb_path, png_size


def inspect_png(data):
    size = png_size(data)
    purchase = observed_purchase(BytesIO(data))
    board = observe_board(BytesIO(data))
    return {"size": size, "page": purchase["page"], "purchase": purchase,
            "board": board, "ownership": "unknown"}


def preview(serial, count, *, adb=None, runner=subprocess.run):
    if not serial or serial.startswith("-") or count < 1:
        raise ValueError("expected a device serial and a positive frame count")
    exe = str(adb) if adb is not None else adb_path()
    for index in range(1, count + 1):
        started = time.monotonic()
        response = runner([exe, "-s", serial, "exec-out", "screencap", "-p"],
                          capture_output=True, check=True, timeout=15)
        capture_ms = round((time.monotonic() - started)*1000)
        observation = inspect_png(response.stdout)
        yield {"frame": index, "capture_ms": capture_ms,
               "recognition_ms": round((time.monotonic() - started)*1000)-capture_ms,
               **observation}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--adb")
    args = parser.parse_args()
    try:
        for result in preview(args.serial, args.frames, adb=args.adb):
            print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
