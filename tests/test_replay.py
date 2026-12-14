import json
from pathlib import Path
import unittest
from replay import replay

CASE = Path(__file__).resolve().parents[1] / "samples/rounds.json"


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads(CASE.read_text(encoding="utf8"))
        self.frames = self.case["frames"]

    def actions(self):
        return [e["action"] for e in replay(self.case)]

    def test_modes(self):
        for mode in ("joint", "solo"):
            self.case["config"]["mode"] = mode
            actions = self.actions()
            self.assertEqual(actions[4:10], ["select", "confirm", "verified",
                                             "wait", "ready", "verified"])
            self.assertEqual(actions.count("ready"), 5)
            self.assertEqual(actions.count("record"), 1)
            self.assertEqual(actions.count("pause"), 0)

    def test_wrong_detail(self):
        for key, value in [("cost", 3), ("name", "乙"), ("slot", 1)]:
            self.setUp()
            self.frames[5]["detail"][key] = value
            self.assertEqual(self.actions()[5], "pause")
            self.assertNotIn("confirm", self.actions())

    def test_no_unverified_payment(self):
        for key, value in [("round", 2), ("gold", 4), ("own", False),
                           ("revision", 1), ("game", "other")]:
            self.setUp()
            self.frames[6][key] = value
            self.assertNotEqual(self.actions()[6], "verified")

    def test_unsafe_context(self):
        for key, value in [("remaining_ms", 30), ("own", False), ("gold", 1),
                           ("revision", 2), ("slots", [None]*4)]:
            self.setUp()
            self.frames[4][key] = value
            self.assertNotIn("select", self.actions())

    def test_interruptions(self):
        for page in ("stop", "disconnected", "permission_lost"):
            self.frames[5]["page"] = page
            actions = self.actions()
            self.assertEqual(actions[5], "pause")
            self.assertEqual(set(actions[6:]), {"wait"})
