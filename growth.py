"""Project only documented, explicitly scheduled trigger sources (docs/growth.md)."""

from lineups import catalog, membership

# Targets, normal fixed gain, or (counter, divisor, gain per step, normal cap).
REST = {
    "深靛": (("伊比利亚",), 3),
    "棘刺": (("伊比利亚", "奥术"), ("sale_total", 1, 1, 16)),
    "引星棘刺": (("伊比利亚", "迅捷"), 16),
    "溯光星源": (("奥术",), ("spent", 3, 2, 18)),
    "风絮": (("炎", "聚合"), ("acquired", 1, 2, 16)),
    "夕": (("炎", "奥术"), ("acquired", 1, 2, 24)),
    "卡达": (("奥术", "灵巧"), 1),
    "迷迭香": (("精准", "助力"), 10),
}
PHASES = ("rest_end", "battle_end", "defense")


def active_tags(deployed, declared):
    """Only credit explicitly active tags supported by distinct deployed operators."""
    if not isinstance(deployed, list) or not isinstance(declared, list):
        return None
    if any((name, "普通") not in catalog()[1] for name in deployed):
        return None
    return {tag for tag, info in membership(deployed).items()
            if tag in declared and info["count"] >= info["threshold"]}


def project(frame, core, forecast):
    """Missing evidence excludes the forecast instead of crediting assumed layers."""
    current = frame.get("current_layers")
    final = active_tags(forecast.get("final_deployed"), forecast.get("final_active"))
    windows = forecast.get("windows")
    if (frame.get("own") is not True or not isinstance(current, dict)
            or final is None or not isinstance(windows, (list, tuple))):
        return None
    layers = {tag: current.get(tag) for tag in core}
    if any(type(n) is not int or n < 0 for n in layers.values()):
        return None
    last = (frame["round"], -1)
    contributions = []
    for window in windows:
        phase, number = window.get("phase"), window.get("round")
        if phase not in PHASES or type(number) is not int:
            return None
        key = (number, PHASES.index(phase))
        if key <= last:
            return None
        last = key
        if phase == "defense":
            continue
        deployed = window.get("deployed")
        active = active_tags(deployed, window.get("active"))
        sources = window.get("sources")
        if active is None or not isinstance(sources, dict) or not sources.keys() <= set(deployed):
            return None
        for name, state in sources.items():
            if state not in ("普通", "精锐"):
                return None
            if phase == "battle_end" and name == "流明":
                tags, gain = ("伊比利亚", "聚合"), window.get("survivors")
                if type(gain) is not int or gain < 0:
                    return None
            elif phase == "rest_end" and name in ("帕拉斯", "隐德来希"):
                traits = catalog()[1]
                tags = list(traits[name, state])
                gain = 12 if name == "隐德来希" else 9
                if name == "帕拉斯" and window.get("front") != "empty":
                    front = traits.get((window.get("front"), "普通"))
                    if not front or window.get("front") not in deployed:
                        return None
                    tags.extend(tag for tag in front if tag not in tags)
            elif phase == "rest_end" and name in REST:
                tags, gain = REST[name]
                if isinstance(gain, tuple):
                    field, divisor, step, cap = gain
                    count = window.get(field)
                    if type(count) is not int or count < 0:
                        return None
                    gain = min(cap, count // divisor * step)
            else:
                return None
            gain *= 2 if state == "精锐" else 1
            delta = {tag: gain for tag in tags if tag in layers and tag in active}
            for tag, value in delta.items():
                layers[tag] += value
            contributions.append(dict(round=number, phase=phase, unit=name, delta=delta))
    effective = {tag: n if tag in final else 0 for tag, n in layers.items()}
    return dict(layers=effective, common=min(effective.values()), contributions=contributions,
                schedule=[(w["round"], w["phase"]) for w in windows])
