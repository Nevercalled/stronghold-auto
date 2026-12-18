import unittest

from board20 import LAYOUT
from live_advice import live_advice


class LiveAdviceTests(unittest.TestCase):
    def test_purchase_requires_repeat_and_affordability(self):
        shop = {"size": (2400, 1080), "page": "shop", "board": {},
                "purchase": {"gold": 2, "slots": [{"name": "角峰", "cost": 2}, {"name": "拜松", "cost": 3}]}}
        self.assertEqual(live_advice(shop, None), {})
        self.assertEqual(live_advice(shop, shop)["purchases"], [{"name": "角峰", "cost": 2, "slot": 1}])
        changed = dict(shop, purchase=dict(shop["purchase"], slots=[{"name": "拜松", "cost": 2}, None]))
        self.assertEqual(live_advice(shop, changed)["purchases"], [])

    def test_calibrated_deploy_then_direction(self):
        before = {"size": (2400, 1080), "page": "shop", "purchase": {},
                  "board": {"phase": "preparation", "layout": LAYOUT, "bench": {"8": "角峰"},
                            "cells": {"left-ground": "empty"}, "remaining": 1}}
        self.assertEqual(live_advice(before, before)["placement"]["point"], (938, 446))
        selected = dict(before, page="direction", board={"phase": "direction", "layout": LAYOUT,
                                                         "cell": "left-ground", "unit": "角峰"})
        advice = live_advice(selected, selected)["placement"]
        self.assertEqual((advice["action"], advice["facing"]), ("turn", "east"))
        occupied = dict(before, board=dict(before["board"], cells={"left-ground": "unknown"}))
        self.assertNotIn("placement", live_advice(occupied, occupied))
        wrong_board = dict(selected, board=dict(selected["board"], layout="other"))
        self.assertNotIn("placement", live_advice(wrong_board, wrong_board))
