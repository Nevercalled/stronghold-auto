"""Read-only 1600x900 quick simulation replay. Never sends input."""
import json
from pathlib import Path
from PIL import Image
from combat import classify_combat
from vision import feature, inspect, match

REF = json.loads(Path(__file__).with_name("quick16.json").read_text(encoding="utf8"))


def classify(frame, groups):
    boxes = {k: [b for b, _ in items] for k, items in groups.items()}
    refs = {k: [v for _, v in items] for k, items in groups.items()}
    return match(frame, boxes, refs)


def name_mask(frame, x):
    crop = frame.crop((x-52, 833, x+8, 858))
    low, high = crop.getextrema()
    return crop.point(lambda v: 255 if v > (low+high)/2 else 0)


def observe(path):
    with Image.open(path) as image:
        if image.size != (1600, 900):
            return classify_combat(image.convert("L"))
        frame = image.convert("L")
    dialog = classify(frame, REF["dialogs"])
    if dialog != "unknown":
        return {"page": dialog}
    pages = REF["pages"]
    # The shop controls stay visible behind the purchase details.
    if classify(frame, {"detail": pages["detail"]}) == "detail":
        return {"page": "detail"}
    page = classify(frame, {k: v for k, v in pages.items() if k != "detail"})
    if page == "unknown":
        combat = classify_combat(frame)
        return combat if combat["page"] != "unknown" else inspect(path)
    if page != "shop":
        return {"page": page}
    cards = REF["cards"]
    slots = []
    layout = classify(frame, REF["layout"]).removesuffix("dim")
    if layout == "unknown":
        return {"page": "unknown"}
    for x in (458, 660, 863, 1065, 1268)[5-int(layout):]:
        box = (x-35, 684, x+86, 803)
        name = match(frame, {k: [box] for k in cards}, {k: [v] for k, v in cards.items()})
        if name == "unknown":
            # The pulsing highlight obscures the portrait. Check the name strip.
            strip = (0, 0, 60, 25)
            lit = REF["lit"]
            mask = name_mask(frame, x)
            hits = {k.split("_")[0] for k, v in lit.items()
                    if match(mask, {k: [strip]}, {k: [v]}) == k}
            if len(hits) == 1:
                name = hits.pop()
        slots.append(name)
    return {"page": page, "round": classify(frame, REF["round"]),
            "gold": classify(frame.point(lambda p: 255 if p > 145 else 0), REF["gold"]), "slots": slots}


def stable_shop(paths):
    """Return only a complete shop repeated in two consecutive captures."""
    previous = None
    seen = set()
    for path in paths:
        key = Path(path).resolve()
        if key in seen:
            raise ValueError("Repeated capture path")
        seen.add(key)
        state = observe(path)
        if (state["page"] != "shop" or state["round"] == "unknown"
                or state["gold"] == "unknown" or "unknown" in state["slots"]):
            previous = None
            continue
        if state == previous:
            return state
        previous = state
    return {"page": "unknown"}


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        print(path, observe(path))
