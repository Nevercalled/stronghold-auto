"""Decisions backed by consecutive live observations and calibrated coordinates."""
from board20 import LAYOUT, MOVES, SIZE


def live_advice(current, previous):
    """Return independently verified shop candidates and placement advice."""
    if previous is None or current.get("size") != previous.get("size"):
        return {}
    result = {}
    current_shop = current["purchase"]
    prior_shop = previous["purchase"]
    gold = current_shop.get("gold")
    if (current["page"] == previous["page"] == "shop"
            and type(gold) is int and gold >= 0 and gold == prior_shop.get("gold")):
        cards = current_shop.get("slots", [])
        prior_cards = prior_shop.get("slots", [])
        if len(cards) == len(prior_cards):
            candidates = []
            for i, (card, prior) in enumerate(zip(cards, prior_cards), 1):
                if (isinstance(card, dict) and card == prior and card.get("name")
                        and type(card.get("cost")) is int and 0 < card["cost"] <= gold):
                    candidates.append(dict(card, slot=i))
            result["purchases"] = candidates

    board = current["board"]
    prior = previous["board"]
    if tuple(current["size"]) != SIZE or board != prior or board.get("layout") != LAYOUT:
        return result

    for (bench, cell, facing), (placement, direction) in MOVES.items():
        # The calibration currently identifies this single operator and cell.
        unit = "角峰"
        if (current["page"] == "shop" and board.get("phase") == "preparation"
                and board.get("bench", {}).get(bench) == unit
                and board.get("cells", {}).get(cell) == "empty"
                and (board.get("remaining") or 0) > 0):
            result["placement"] = dict(action="deploy", unit=unit, cell=cell, bench=bench,
                                       facing=facing, point=placement[2:4])
        elif (current["page"] == "direction" and board.get("phase") == "direction"
              and board.get("unit") == unit and board.get("cell") == cell):
            result["placement"] = dict(action="turn", unit=unit, cell=cell,
                                       facing=facing, point=direction[:2])
    return result
