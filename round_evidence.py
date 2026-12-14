"""Verify an annotated chronological round from captured screenshots."""
from board16 import observe_board, verify_deployment
from capture_run import observed_purchase


def verify_purchase(before, detail, after):
    if ([frame["page"] for frame in (before, detail, after)] != ["shop", "detail", "shop"]
            or before.get("round") in (None, "unknown")
            or not before["round"] == detail.get("round") == after.get("round")
            or before.get("gold") in (None, "unknown") or after.get("gold") in (None, "unknown")
            or before["gold"] != detail.get("gold")):
        return "unknown"
    offer = detail["detail"]
    slot = offer["slot"]
    if not 0 <= slot < len(before["slots"]) or len(before["slots"]) != len(after["slots"]):
        return "unknown"
    card = {"name": offer["name"], "cost": offer["cost"]}
    if before["slots"][slot] != card or after["slots"][slot] != "empty":
        return "unknown"
    if int(before["gold"]) - int(after["gold"]) != offer["cost"]:
        return "unknown"
    pairs = [(a, b) for i, (a, b) in enumerate(zip(before["slots"], after["slots"])) if i != slot]
    if any(a is not None and b is not None and a != b for a, b in pairs):
        return "unknown"
    return "partial" if any(a is None or b is None for a, b in pairs) else "verified"


def replay_round(steps, folder):
    last = None
    report = []
    for step in steps:
        files = step["frames"]
        if files != sorted(set(files)) or (last and files[0] < last):
            raise ValueError("expected chronological capture sequence")
        last = files[-1]
        paths = [folder / file for file in files]
        kind = step["kind"]
        if kind == "deployment":
            evidence = [observe_board(path) for path in paths]
            status = verify_deployment(*evidence, **step["target"])
        else:
            evidence = [observed_purchase(path) for path in paths]
            if kind == "purchase":
                status = verify_purchase(*evidence)
            elif kind == "battle_transition":
                before, after = evidence
                status = ("observed" if before["page"] == "shop" and after["page"] == "battle"
                          else "unknown")
            else:
                raise ValueError(f"unknown round step {kind}")
        report.append(dict(kind=kind, status=status, frames=files, evidence=evidence))
    return report
