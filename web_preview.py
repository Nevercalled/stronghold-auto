"""Build a standalone Web workbench from the existing offline replay cases."""
from contextlib import closing
from itertools import combinations
import json
import os
import shutil
import sqlite3
import subprocess

from board20 import SIZE, observe_board
from replay import ROOT, replay
from settlement import summarize
from shop_advice import shop_advice

OUTPUT = ROOT / "build/previews/assistant-web.html"


def asset_catalog():
    folder = OUTPUT.parent / "reference-assets"
    manifest = folder / "manifest.json"
    if not manifest.is_file():
        return {}
    return {
        kind: {name: dict(asset, url=f"reference-assets/{asset['file']}")
               for name, asset in entries.items() if (folder / asset["file"]).is_file()}
        for kind, entries in json.loads(manifest.read_text(encoding="utf8")).items()
    }


def read_case(name):
    return json.loads((ROOT / "samples" / f"{name}.json").read_text(encoding="utf8"))


def map_catalog():
    path = ROOT / "build/research/catalog.sqlite"
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro")) as database:
        boards = [json.loads(terrain) for (terrain,) in database.execute("SELECT terrain FROM maps ORDER BY id")]
    return [
        {key: board[key] for key in ("id", "name", "cells", "routes")}
        | {"terrain": board.get("terrain", {}), "first_col": -2}
        for board in boards
    ]


def reference_catalog():
    path = ROOT / "build/research/catalog.sqlite"
    if not path.is_file():
        return {key: {} for key in ("operators", "equipment", "covenants", "strategies", "bosses")}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro")) as database:
        operators = {
            name: dict(tier=tier, forms=[json.loads(value).get("traits", []) for value in (normal, elite)])
            for name, tier, normal, elite in database.execute(
                "SELECT name, tier, normal, elite FROM operators ORDER BY tier DESC, name")
        }
        for name, covenant in database.execute(
                "SELECT operator, covenant FROM membership ORDER BY kind DESC, covenant"):
            operators[name].setdefault("covenants", []).append(covenant)
        covenants = {
            name: dict(kind=kind, required=required, effects=json.loads(effects) or [])
            for name, kind, required, effects in database.execute("SELECT name, kind, required, effects FROM covenants")
        }
        equipment = {
            name: dict(tier=tier, forms=[value.get("effectDescription") for value in
                                       (json.loads(normal) or {}, json.loads(elite) or {})])
            for name, tier, normal, elite in database.execute("SELECT name, tier, normal, elite FROM equipment")
        }
        strategy_source = database.execute("SELECT payload FROM sources WHERE name='strategies'").fetchone()
        strategies = {
            entry["name"]: {key: entry.get(key) for key in ("initiator", "description", "unlockRequirement")}
            for entry in json.loads(strategy_source[0])["strategies"]
        } if strategy_source else {}
        bosses = {
            name: {key: entry.get(key) for key in ("enemyIndex", "description", "abilityList")}
            for name, raw in database.execute("SELECT name, detail FROM bosses")
            for entry in [json.loads(raw)]
        }
    return dict(operators=operators, equipment=equipment, covenants=covenants, strategies=strategies, bosses=bosses)


def phone_board_replay():
    folder = ROOT / "build/live-deploy-kaigaku"
    shop = ROOT / "captures/1797401525662554000.png"
    frames = [
        (shop, "shop", 6, (930, 355)),
        (ROOT / "captures/1797401531591656000.png", "shop", 4, (930, 355)),
        (folder / "face-guard.png", "direction", 4, (953, 420)),
        (folder / "face-after-2.png", "shop", 4, (940, 359)),
    ]
    if not all(path.is_file() for path, *_ in frames):
        return None
    observed = [observe_board(path, page=page) for path, page, *_ in frames]
    before, receipt, direction, placed = observed
    cell = "left-ground"
    unit = "角峰"
    if (not before.get("layout") or before.get("layout") != receipt.get("layout")
            or receipt.get("bench", {}).get("8") != unit or receipt.get("cells", {}).get(cell) != "empty"
            or direction.get("unit") != unit or direction.get("cell") != cell
            or placed.get("cells", {}).get(cell) != unit or placed.get("facings", {}).get(cell) != "east"):
        return None

    def source(path):
        return dict(url=os.path.relpath(path, OUTPUT.parent), size=SIZE)

    cards = [{"name": "盟约之币", "cost": 1}, {"name": "褐果", "cost": 2},
             {"name": "摆渡人", "cost": 2}, {"name": unit, "cost": 2}]
    portraits = {
        "褐果": dict(source(shop), crop=(1485, 816, 140, 140)),
        "摆渡人": dict(source(shop), crop=(1728, 815, 140, 140)),
        unit: dict(source(shop), crop=(1974, 811, 140, 140)),
    }
    decisions = [
        dict(action="select", reason="phone_offer", slot=4),
        dict(action="deploy", reason="phone_deploy", unit="guard", cell=cell, facing="east"),
        dict(action="turn", reason="phone_facing", unit="guard", cell=cell, facing="east"),
        dict(action="verified", reason="phone_placed", cell=cell, facing="east"),
    ]
    events = []
    for i, ((path, page, gold, point), board, result) in enumerate(
            zip(frames, observed, decisions, strict=True)):
        frame = dict(id=i + 1, game="phone-desert", round=1, own=True, page=page, gold=gold,
                     capture=dict(source(path), crop=(300, 135, 1840, 635), point=point),
                     remaining_deployments=board.get("remaining"))
        if page == "shop":
            frame["slots"] = cards if i == 0 else [*cards[:3], "empty"]
        if i != 0:
            frame["board"] = {"units": [{"id": "guard", "name": unit, "cell": cell if i >= 2 else None,
                                         "facing": "east" if i == 3 else None}]}
        events.append(dict(result, observation=frame))
    return dict(source="annotated", config={"mode": "solo", "targets": [unit]}, events=events,
                title="个人极速 · 沙漠地图", portraits=portraits)


def build_data():
    shop = read_case("phone-purchase")
    targets = shop["config"]["targets"]
    variants = []
    for size in range(len(targets) + 1):
        for subset in combinations(targets, size):
            case = dict(shop, config=dict(shop["config"], targets=list(subset)))
            events = [
                dict(event, observation=frame)
                for frame, event in zip(shop["frames"], shop_advice(case), strict=True)
            ]
            variants.append(dict(targets=subset, events=events))

    cases = {name: read_case(name) for name in ("economy", "positioning", "growth", "integrated")}
    cases["match"] = read_case("workbench-session")
    cases["settlement"] = next(case for case in read_case("phase-one")
                               if case.get("difficulty") == "终极模拟")
    scenarios = {}
    for name, case in cases.items():
        events = []
        for event in replay(case):
            if "slot" in event:
                event = dict(event, slot=event["slot"] + 1)
            if event["action"] == "record" and "brief" in case:
                event["settlement"] = summarize(event["observation"], case["brief"]["core"], event["reason"])
            events.append(event)
        scenarios[name] = dict(source=case["source"], config=case["config"], events=events,
                               difficulty=case.get("difficulty"), brief=case.get("brief"))
    scenarios["shop"] = dict(source=shop["source"], config=shop["config"], variants=variants)
    if phone_board := phone_board_replay():
        scenarios["phone_board"] = phone_board
        scenarios["match"]["portraits"] = dict(phone_board["portraits"])
    bison = ROOT / "captures/1797225942071971000.png"
    if bison.is_file():
        scenarios["match"].setdefault("portraits", {})["拜松"] = {
            "url": os.path.relpath(bison, OUTPUT.parent), "size": SIZE, "crop": (1974, 811, 140, 140)
        }
    return scenarios


def main():
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("npm is required to build the Svelte workbench")
    subprocess.run([npm, "--prefix", str(ROOT / "web"), "run", "build"], check=True)
    bundle = ROOT / "build/web"
    script = (bundle / "workbench.js").read_text(encoding="utf8").replace("</script", r"<\/script")
    styles = (bundle / "workbench.css").read_text(encoding="utf8").replace("</style", r"<\/style")
    template = (ROOT / "web/workbench.html").read_text(encoding="utf8")
    data = json.dumps(dict(scenarios=build_data(), maps=map_catalog(),
                           catalog=reference_catalog(), assets=asset_catalog()), ensure_ascii=False)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(template.replace("/* workbench-styles */", styles)
                      .replace("/* workbench-bundle */", script)
                      .replace("/* workbench-data */", data.replace("<", r"\u003c")),
                      encoding="utf8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
