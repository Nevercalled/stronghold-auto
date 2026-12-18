"""Read selected positions on the recorded 1600x900 desert board."""
import json
from pathlib import Path

from PIL import Image

from board_hud import deployment_capacity
from quick16 import observe
from vision import match

DATA = json.loads(Path(__file__).with_name("board16.json").read_text(encoding="utf8"))
LAYOUT = "quick-desert-1600x900"


def hit(frame, box, reference):
    return match(frame, {"anchor": [box]}, {"anchor": [reference]}) == "anchor"


def identities(frame, groups):
    return {cell: match(frame, {name: [box] for name in refs},
                        {name: [value] for name, value in refs.items()})
            for cell, (box, refs) in groups.items()}


def direction(frame):
    matched = []
    for key, variant in DATA["direction"].items():
        if hit(frame, *variant["cancel"]) and hit(frame, *variant["unit"]):
            matched.append((key.split("-")[0], variant["name"]))
    if len(matched) == 1:
        cell, unit = matched[0]
        return {"phase": "direction", "layout": LAYOUT, "cell": cell, "unit": unit}
    return {"phase": "unknown"}


def east_marker(image, cell):
    if cell not in DATA["facing"]:
        return None
    box, reference = DATA["facing"][cell]
    crop = image.crop(box)
    colors = zip(*[iter(crop.tobytes())]*3)
    mask = Image.new("L", crop.size)
    mask.putdata([255 if r > 180 and 85 < g < 190 and b < 62 and r-g > 45 else 0
                  for r, g, b in colors])
    return "east" if hit(mask, (0, 0, *mask.size), reference) else None


def observe_board(path):
    state = observe(path)
    with Image.open(path) as source:
        if source.size != (1600, 900):
            return {"phase": "unknown"}
        image = source.convert("RGB")
    frame = image.convert("L")
    if state["page"] in ("direction", "unknown"):
        return direction(frame)
    if state["page"] != "shop" or not all(hit(frame, box, ref) for box, ref in DATA["anchors"]):
        return {"phase": "unknown"}
    cells = identities(frame, DATA["tiles"])
    facings = {cell: east_marker(image, cell) for cell, name in cells.items()
               if name not in ("empty", "unknown")}
    return {"phase": "preparation", "layout": LAYOUT, "cells": cells, "facings": facings,
            "bench": identities(frame, DATA["bench"]),
            "remaining": deployment_capacity(path, state)}


def verify_deployment(before, selection, after, *, unit, bench_slot, cell, facing, layout=LAYOUT):
    """Check a placement into an empty cell with distinct before/after evidence."""
    if (before.get("phase") != "preparation" or selection.get("phase") != "direction"
            or after.get("phase") != "preparation"
            or any(x.get("layout") != layout for x in (before, selection, after))):
        return "unknown"
    if selection["unit"] != unit or selection["cell"] != cell:
        return "wrong_target"
    if before["cells"].get(cell) not in ("empty", "unknown", None):
        return "occupied_cell"
    prior, final = before["remaining"], after["remaining"]
    if (before["bench"].get(bench_slot) == unit and after["bench"].get(bench_slot) == "empty"
            and before["cells"].get(cell) == "empty" and after["cells"].get(cell) == unit
            and after["facings"].get(cell) == facing and facing is not None
            and prior is not None and final is not None and prior - final == 1):
        return "verified"
    return "unknown"


def replay_placements(cases, folder):
    results = []
    for case in cases:
        files = [case[key] for key in ("before", "selection", "after")]
        if len(set(files)) != 3 or any(Path(name).name != name for name in files):
            raise ValueError("deployment requires three distinct capture paths")
        before, selection, after = (observe_board(folder / name) for name in files)
        target = {key: case[key] for key in ("unit", "bench_slot", "cell", "facing")}
        result = verify_deployment(before, selection, after, **target)
        results.append(dict(case=case, result=result, before=before, selection=selection, after=after))
    return results
