"""Evidence for the calibrated phone viewport and one desert ground tile."""
import json
from pathlib import Path

from PIL import Image

from vision import feature, inspect_replay

DATA = json.loads(Path(__file__).with_name("board20.json").read_text(encoding="utf8"))
LAYOUT = "quick-desert-2400x1080"
SIZE = (2400, 1080)
MOVES = {
    ("8", "left-ground", "east"): ((1615, 692, 938, 446, 650), (953, 420, 1190, 420, 350)),
}


def hit(frame, signature, limit=9):
    box, expected = signature
    return sum(abs(a-b) for a, b in zip(feature(frame, box), expected))/len(expected) <= limit


def identity(frame, variants):
    found = [name for name, signature in variants.items() if hit(frame, signature)]
    return found[0] if len(found) == 1 else "unknown"


def east_mask(image):
    box = (323, 112, 331, 127)
    crop = image.crop(box).convert("RGB")
    mask = Image.new("L", crop.size)
    channels = iter(crop.tobytes())
    mask.putdata([255 if r > 180 and 85 < g < 190 and b < 62 and r-g > 45 else 0
                  for r, g, b in zip(channels, channels, channels)])
    return mask


def observe_board(path, *, page=None):
    page = inspect_replay(path)["page"] if page is None else page
    if page not in ("shop", "direction"):
        return {"phase": "unknown"}
    with Image.open(path) as image:
        if image.size != SIZE:
            return {"phase": "unknown"}
        color = image.convert("RGB").resize((800, 360))
    frame = color.convert("L")
    if page == "direction" and hit(frame, DATA["unit_title"]):
        cells = [cell for cell, anchors in DATA["direction"].items()
                 if all(hit(frame, anchor) for anchor in anchors)]
        if len(cells) == 1:
            return {"phase": "direction", "layout": LAYOUT, "cell": cells[0], "unit": "角峰"}
        return {"phase": "unknown"}
    if page != "shop" or not hit(frame, DATA["map"]):
        return {"phase": "unknown"}

    tile = identity(frame, DATA["tile"])
    bench = identity(frame, DATA["bench"])
    remaining = identity(frame, DATA["remaining"])
    if tile == "unknown" and bench == "unknown":
        return {"phase": "unknown"}
    return {"phase": "preparation", "layout": LAYOUT, "cells": {"left-ground": tile},
            "bench": {"8": bench}, "remaining": int(remaining) if remaining.isdigit() else None,
            "facings": {"left-ground": "east" if tile == "角峰" and hit(east_mask(color), DATA["east"])
                        else None}}
