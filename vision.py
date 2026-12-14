"""Read-only recognition of the 16:9 lobby and calibrated 20:9 screens."""
import json
from pathlib import Path
from PIL import Image

# Regions in an 800 x 360 logical viewport. Match both anchors independently.
REGIONS = {
    "joint": [(325,108,470,153),(615,271,771,293)],
    "solo": [(325,108,470,153),(615,271,771,293)],
    "quick": [(651,148,755,186),(680,314,776,345)],
    "info": [(207,9,315,31),(666,318,735,341)],
    "strategy": [(274,11,361,32),(325,65,433,86)],
    "amiya": [(651,185,701,200),(660,317,744,343)],
    "squad": [(274,11,383,32),(666,318,735,341)],
    "direction": [(240,71,267,95),(726,285,781,332)],
    "shop": [(646,219,790,241),(338,273,370,283)],
}
CARD = (635,281,700,344)
GOLD = (754,260,764,269)


def feature(frame, box):
    return list(frame.crop(box).resize((16, 8), Image.Resampling.BOX).tobytes())


def match(frame, boxes, references):
    distances = {}
    for label, ref in references.items():
        errors = []
        for box, values in zip(boxes[label], ref):
            sample = feature(frame, box)
            errors.append(sum(abs(a-b) for a,b in zip(sample, values))/len(sample))
        distances[label] = max(errors)
    best = min(distances, key=distances.get)
    if distances[best] > 9 or sum(v < distances[best]+5 for v in distances.values()) > 1:
        return "unknown"
    return best


def inspect(path):
    with Image.open(path) as image:
        if image.width * 9 == image.height * 16:
            # Achievement statistics and both mode labels on the MuMu lobby.
            boxes = {"lobby": [(92,70,151,87), (580,341,649,365), (681,341,760,365)]}
            refs = json.loads(Path(__file__).with_name("lobby.json").read_text(encoding="utf-8"))
            frame = image.convert("L").resize((800,450))
            return {"page": match(frame, boxes, refs)}
        if image.width * 9 != image.height * 20:
            return {"page": "unknown"}
        frame = image.convert("L").resize((800,360))
    refs = json.loads(Path(__file__).with_name("anchors.json").read_text(encoding="utf-8"))
    page = match(frame, REGIONS, refs["page"])
    result = {"page": page}
    if page == "shop":
        for field, box in [("slot4", CARD), ("gold", GOLD)]:
            result[field] = match(frame, {key:[box] for key in refs[field]}, refs[field])
    return result


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        print(path, inspect(path))
