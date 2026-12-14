import json
import unittest

from replay import ROOT, replay


class FormationTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/formation.json").read_text(encoding="utf8"))

    def actions(self):
        return [event["action"] for event in replay(self.case)]

    def test_formation(self):
        self.assertEqual(self.actions(), [
            "wait", "deploy", "verified", "wait", "swap", "verified", "wait",
            "promote", "verified", "wait", "ready", "wait",
        ])

    def test_missing_verification_pauses(self):
        frames = self.case["frames"]
        for frame in frames[2:5]:
            frame["board"] = frames[0]["board"]
        self.assertEqual(self.actions()[2:6], ["wait", "wait", "pause", "wait"])

    def test_unknown_map(self):
        self.case["config"]["layouts"] = {}
        self.assertEqual(set(self.actions()), {"wait"})
