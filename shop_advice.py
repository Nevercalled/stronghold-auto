"""Replay read-only shop advice from annotated observations."""
import argparse
import json
from pathlib import Path

from lineups import lock_route
from replay import decision_stream

SHOP_SIZES = {"quick16": (1600, 900), "phone20": (2400, 1080)}


def shop_advice(case):
    if case["source"] not in ("annotated", "synthetic"):
        raise ValueError("expected annotated or synthetic observations")
    config = case["config"]
    route = lock_route(config) if "plan" in config else None
    layout = None
    last_frame = -1
    with decision_stream(config, route, shop_advice=True) as step:
        for frame in case["frames"]:
            view = dict(frame, own=frame.get("own") is True)
            observed_layout = frame.get("layout")
            valid_layout = (observed_layout in SHOP_SIZES
                            and tuple(frame.get("size") or ()) == SHOP_SIZES[observed_layout])
            if frame["id"] > last_frame:
                last_frame = frame["id"]
                if view["page"] in ("shop", "detail"):
                    slot_count = view.get("slot_count", len(view.get("slots", [])))
                    if (not valid_layout or layout not in (None, observed_layout)
                            or (view["page"] == "shop" and slot_count != len(view.get("slots", [])))):
                        view["page"] = "unknown"
                    layout = observed_layout if valid_layout else None
            result = step(view)
            if result["action"] in ("select", "confirm"):
                card = (view["slots"][result["slot"]] if result["action"] == "select"
                        else view["detail"])
                result.update(slot=result["slot"] + 1, name=card["name"], cost=card["cost"],
                              revision=frame["revision"], remaining_ms=frame["remaining_ms"])
            yield dict(frame=frame["id"], game=frame["game"], round=frame.get("round"),
                       page=frame["page"], **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    args = parser.parse_args()
    case = json.loads(args.case.read_text(encoding="utf8"))
    for result in shop_advice(case):
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
