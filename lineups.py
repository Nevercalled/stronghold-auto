"""Offline route and membership checks. Native counts are not activation evidence."""
from collections import Counter
import csv
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "research"
# docs/lineups.md, in order. These are candidates, not validated clear rates.
ROUTES = {
    "survival": "蓝毒 瑰盐 海沫 旅骨 温蒂 流明 车尔尼 夜莺".split(),
    "ranged": "蓝毒 瑰盐 海沫 旅骨 流明 棘刺 空弦 霍尔海雅".split(),
    "joint": "旅骨 海沫 蓝毒 流明 温蒂 引星棘刺 青枳 夜莺".split(),
}


def rows(file):
    with (DATA / file).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


@lru_cache(maxsize=1)
def catalog():
    thresholds = {r["盟约"]: int(r["激活人数"]) for r in rows("covenants.csv")}
    traits = {}
    for row in rows("traits.csv"):
        key = row["干员"], row["状态"]
        tags = tuple(row["原生归属"].split("/"))
        if key in traits or not set(tags) <= thresholds.keys():
            raise ValueError(f"invalid catalog entry {key}")
        traits[key] = tags
    return thresholds, traits


def membership(names):
    thresholds, traits = catalog()
    counts = Counter(tag for name in set(names) for tag in traits[name, "普通"])
    return {tag: {"count": count, "threshold": thresholds[tag]}
            for tag, count in sorted(counts.items())}


def route_report(key, owned):
    lineup = ROUTES[key]
    return {"route": key, "native": membership(lineup),
            "missing": [name for name in lineup if name not in owned]}


def lock_route(config):
    plan = config["plan"]
    core = plan["core"]
    if len(core) < 2 or len(set(core)) != len(core):
        raise ValueError("need distinct core covenants")
    pool = set(plan["pool"])
    owned = set(plan["initial_owned"])
    routes = []
    for key in ROUTES if plan["route"] == "auto" else [plan["route"]]:
        report = route_report(key, owned)
        if not set(report["missing"]) <= pool:
            continue
        if not all(tag in report["native"] and
                   report["native"][tag]["count"] >= report["native"][tag]["threshold"]
                   for tag in core):
            continue
        routes.append(report)
    if not routes:
        raise ValueError("no available route meets native core counts")
    return min(routes, key=lambda r: len(r["missing"]))


def candidates(frame, route):
    """Only forecasted new members; no implicit duplicates, sales or bench effects."""
    if frame["page"] != "shop" or frame.get("own") is not True:
        return []
    if type(frame.get("bench_free")) is not int or frame["bench_free"] <= 0:
        return []
    if not isinstance(frame.get("owned"), list) or not frame.get("baseline"):
        return []
    missing = set(ROUTES[route["route"]]) - set(frame["owned"])
    result = []
    for i, card in enumerate(frame.get("slots", [])):
        if not isinstance(card, dict) or card["name"] not in missing:
            continue
        forecast = card.get("forecast")
        if forecast and forecast.get("legal") is True:
            result.append((i, forecast))
    return result
