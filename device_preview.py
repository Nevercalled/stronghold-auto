"""Read-only device capture and recognition for concentrated integration testing."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import time

from PIL import Image

from board16 import observe_board
from board20 import observe_board as observe_phone_board
from capture_run import observed_purchase
from device import adb_path, png_size
from vision import inspect_replay, read_phone_gold


def inspect_png(data):
    size = png_size(data)
    purchase = observed_purchase(BytesIO(data))
    if purchase["page"] == "unknown" and size == (2400, 1080):
        purchase = inspect_replay(BytesIO(data))
    if size == (2400, 1080) and purchase.get("gold", "unknown") == "unknown":
        if (gold := read_phone_gold(BytesIO(data))) != "unknown":
            purchase["gold"] = gold
    if size == (2400, 1080) and purchase["page"] == "squad":
        with Image.open(BytesIO(data)) as image:
            button = image.crop((2199, 945, 2319, 1017)).convert("RGB")
            green = sum(g >= 110 and g - r >= 35 and b - r >= 20
                        for r, g, b in button.get_flattened_data())
            purchase["can_ready"] = green > button.width * button.height / 2
    if size == (1600, 900):
        board = observe_board(BytesIO(data))
    elif size == (2400, 1080):
        board = observe_phone_board(BytesIO(data), page=purchase["page"])
    else:
        board = {"phase": "unknown"}
    return {"size": size, "page": purchase["page"], "purchase": purchase,
            "board": board, "ownership": "unknown"}


def preview(serial, count, *, adb=None, runner=subprocess.run, output=None):
    if not serial or serial.startswith("-") or count < 1:
        raise ValueError("expected a device serial and a positive frame count")
    exe = str(adb) if adb is not None else adb_path()
    for index in range(1, count + 1):
        started = time.monotonic()
        response = runner([exe, "-s", serial, "exec-out", "screencap", "-p"],
                          capture_output=True, check=True, timeout=15)
        capture_ms = round((time.monotonic() - started)*1000)
        observation = inspect_png(response.stdout)
        result = {"frame": index, "capture_ms": capture_ms,
                  "recognition_ms": round((time.monotonic() - started)*1000)-capture_ms,
                  **observation}
        if output is not None:
            path = output / f"{index:04d}.png"
            with path.open("xb") as image:
                image.write(response.stdout)
            result["file"] = path.name
            with (output / "observations.jsonl").open("a", encoding="utf8") as log:
                print(json.dumps(result, ensure_ascii=False), file=log)
        yield result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--serial")
    source.add_argument("--png", type=Path, nargs="+", help="inspect saved PNGs in the given order")
    parser.add_argument("--frames", type=int, default=1)
    parser.add_argument("--adb")
    parser.add_argument("--output", type=Path, help="new directory for device PNGs and observations")
    args = parser.parse_args()
    try:
        if args.png:
            if args.output is not None:
                parser.error("--output requires --serial")
            results = (dict(frame=i, file=path.name, **inspect_png(path.read_bytes()))
                       for i, path in enumerate(args.png, 1))
        else:
            if args.frames < 1 or not args.serial or args.serial.startswith("-"):
                parser.error("expected a device serial and a positive frame count")
            if args.output is not None:
                args.output.mkdir()
            results = preview(args.serial, args.frames, adb=args.adb, output=args.output)
        for result in results:
            print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
