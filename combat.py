"""Recognize calibrated combat HUDs and report settlement fragments separately."""
import json
from pathlib import Path

from PIL import Image

from vision import feature

REFERENCES = json.loads(Path(__file__).with_name("combat.json").read_text(encoding="utf-8"))


def classify_combat(frame, scope="full"):
    if scope not in ("full", "region"):
        raise ValueError("unknown sample scope")
    matches = []
    for page, variants in REFERENCES.items():
        if page.endswith("_fragment") != (scope == "region"):
            continue
        for variant in variants:
            if tuple(variant["size"]) != frame.size:
                continue
            distances = []
            for box, reference in variant["anchors"]:
                observed = feature(frame, box)
                distances.append(sum(abs(a-b) for a, b in zip(observed, reference))/len(reference))
            if max(distances) <= 9:
                matches.append(page)
                break
    if len(matches) != 1:
        return {"page": "unknown"}
    if scope == "region":
        return {"page": "unknown", "evidence": matches[0]}
    return {"page": matches[0]}


def observe_combat(path, scope="full"):
    with Image.open(path) as image:
        return classify_combat(image.convert("L"), scope)
