"""Summarize annotated final evidence without guessing missing fields."""


def summarize(frame, core, reason):
    evidence = frame.get("result") or {}
    outcome = evidence.get("outcome")
    if outcome not in ("win", "loss") or reason != "settled":
        outcome = "unknown"
    layers = evidence.get("covenants") or {}
    effective = {}
    for name in core:
        value = layers.get(name) or {}
        active = value.get("active")
        count = value.get("layers")
        if active is False:
            effective[name] = 0
        elif active is True and type(count) is int and count >= 0:
            effective[name] = count
        else:
            effective[name] = None
    values = list(effective.values())
    common = 0 if 0 in values else min(values) if values and None not in values else None
    return {"outcome": outcome, "effective_layers": effective, "common_layers": common}
