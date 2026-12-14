import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from board16 import observe_board, replay_placements, verify_deployment

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "samples/board-placements.json").read_text(encoding="utf8"))


class Board16Tests(unittest.TestCase):
    def setUp(self):
        self.folder = ROOT / "captures"

    def require_captures(self):
        if not all((self.folder / case[key]).exists() for case in CASES
                   for key in ("before", "selection", "after")):
            self.skipTest("local deployment captures")

    def test_real_placements_and_swap(self):
        self.require_captures()
        result = replay_placements(CASES, self.folder)
        self.assertEqual([entry["result"] for entry in result],
                         ["verified", "verified", "occupied_cell"])

    def test_wrong_selection_and_unconfirmed_facing(self):
        self.require_captures()
        case = CASES[0]
        before, selection, after = (observe_board(self.folder / case[key]) for key in
                                    ("before", "selection", "after"))
        props = dict(unit="角峰", bench_slot="8", cell="r2c2", facing="east")
        self.assertEqual(verify_deployment(before, dict(selection, cell="r3c1"), after, **props),
                         "wrong_target")
        self.assertEqual(verify_deployment(before, selection, selection, **props), "unknown")
        self.assertEqual(verify_deployment(before, selection, dict(after, facings={}), **props),
                         "unknown")

    def test_blank_and_reused_paths(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "blank.png"
            Image.new("RGB", (1600, 900)).save(path)
            self.assertEqual(observe_board(path), {"phase": "unknown"})
            case = dict(CASES[0], before=path.name, selection=path.name)
            with self.assertRaises(ValueError):
                replay_placements([case], Path(folder))

    def test_recorded_round_through_battle(self):
        from round_evidence import replay_round
        steps = json.loads((ROOT / "samples/capture-round.json").read_text(encoding="utf8"))
        if not all((self.folder / file).exists() for step in steps for file in step["frames"]):
            self.skipTest("local first-round sequence")
        results = replay_round(steps, self.folder)
        self.assertEqual([step["status"] for step in results],
                         ["verified", "verified", "verified", "verified", "partial", "observed"])
