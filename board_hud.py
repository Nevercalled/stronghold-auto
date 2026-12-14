"""Observe deployment capacity on the calibrated 1600x900 preparation HUD."""
import json
from pathlib import Path

from PIL import Image

from quick16 import observe
from vision import match

DATA = json.loads(Path(__file__).with_name("board_hud.json").read_text(encoding="utf8"))


def deployment_capacity(path, state=None):
    state = observe(path) if state is None else state
    if state["page"] != "shop":
        return None
    with Image.open(path) as image:
        if image.size != (1600, 900):
            return None
        frame = image.convert("L").point(lambda v: 255 if v > 170 else 0)
    hud = {"hud": [(1394, 476, 1542, 501)]}
    if not any(match(frame, hud, {"hud": [anchor]}) == "hud" for anchor in DATA["anchors"]):
        return None
    refs = DATA["digits"]
    reading = match(frame, {n: [(1565, 478, 1592, 501)] for n in refs},
                    {n: [v] for n, v in refs.items()})
    return int(reading) if reading != "unknown" else None
