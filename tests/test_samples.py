import json
import unittest

from replay import ROOT, replay


class PhaseOneSamples(unittest.TestCase):
    def test_missing_capture_scenarios(self):
        fixtures = json.loads((ROOT / "samples/phase-one.json").read_text(encoding="utf8"))
        self.assertEqual({case["difficulty"] for case in fixtures}, {"规程20", "终极模拟"})
        for case in fixtures:
            with self.subTest(difficulty=case["difficulty"]):
                self.assertEqual(case["source"], "synthetic")
                events = list(replay(case))
                expected = case["expected"]
                self.assertEqual([e["action"] for e in events], expected["actions"])
                result, = [e["settlement"] for e in events if e["action"] == "record"]
                self.assertEqual(result["outcome"], expected["outcome"])
                self.assertEqual(result["common_layers"], expected["common_layers"])
