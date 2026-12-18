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


def read_phone_gold(path):
    """Recognize the phone gold badge independently of the surrounding page."""
    with Image.open(path) as image:
        frame = image.convert("L").resize((800, 360))
    anchors = json.loads(Path(__file__).with_name("anchors.json").read_text(encoding="utf-8"))
    badge = [(737, 257, 751, 270), (767, 257, 778, 270)]
    if match(frame, {"gold": badge}, {"gold": anchors["gold_badge"]}) != "gold":
        return "unknown"
    digits = anchors["gold"]
    return match(frame, {key: [GOLD] for key in digits}, digits)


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


def inspect_replay(path):
    """Distinguish overlays in the phone archive without changing legacy probe labels."""
    state = inspect(path)
    with Image.open(path) as image:
        if image.size != (2400, 1080) or state["page"] not in ("shop", "unknown"):
            return state
        frame = image.convert("L").resize((800, 360))
    dialogs = json.loads(Path(__file__).with_name("phone_dialogs.json").read_text())
    if match(frame, {"upgrade": [(341,330,366,343)]}, {"upgrade": [dialogs["upgrade"]]}) == "upgrade":
        return {"page": "upgrade_confirm"}
    reward = match(frame, {"reward": [(463,260,482,269), (544,260,563,269)]},
                   {"reward": dialogs["reward"]}) == "reward"
    cards = json.loads(Path(__file__).with_name("cards.json").read_text(encoding="utf8"))["cards"]
    for x in range(311, 636, 81):
        sample = feature(frame, (x,281,x+65,344))
        if any(sum(abs(a-b) for a,b in zip(sample, ref)) / len(ref) < 5
               for _, refs in cards for ref in refs.get("confirm", [])):
            return {"page": "reward_confirm" if reward else "confirm"}
    if reward:
        return {"page": "reward"}
    if state["page"] == "unknown":
        pages = json.loads(Path(__file__).with_name("phone_pages.json").read_text())
        boxes = {k: [b for b, _ in items] for k, items in pages.items()}
        refs = {k: [v for _, v in items] for k, items in pages.items()}
        page = match(frame, boxes, refs)
        if page == "shop_joint":
            gold = json.loads(Path(__file__).with_name("anchors.json").read_text())["gold"]
            return {"page": "shop", "layout": "phone-joint-five",
                    "gold": match(frame, {key: [GOLD] for key in gold}, gold)}
        if page == "unknown" and "shop_joint" in pages and "battlefield" in pages:
            # The shop can be collapsed or covered by a selected unit's detail panel.
            anchors = [pages["shop_joint"][0], pages["shop_joint"][-1], pages["battlefield"][0]]
            if match(frame, {"preparation": [box for box, _ in anchors]},
                     {"preparation": [ref for _, ref in anchors]}) == "preparation":
                return {"page": "preparation"}
        return {"page": "shop" if page.startswith("shop_") else page}
    return state
