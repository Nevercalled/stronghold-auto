import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from replay import ROOT, replay
from replay_checkpoint import read_prefix, replay_prefix, write_prefix


class CheckpointTest(unittest.TestCase):
    def setUp(self):
        self.case = json.loads((ROOT / "samples/integrated.json").read_text(encoding="utf8"))

    def test_resume_after_each_pending_action(self):
        expected = {
            "select": "confirm", "confirm": "verified", "deploy": "verified",
            "swap": "verified", "promote": "verified", "ready": "wait",
        }
        reference = list(replay(self.case))
        with TemporaryDirectory() as folder:
            for action, next_action in expected.items():
                with self.subTest(action=action):
                    limit = next(i for i, event in enumerate(reference, 1)
                                 if event["action"] == action)
                    prefix = list(replay(dict(self.case, frames=self.case["frames"][:limit])))
                    path = Path(folder) / f"{action}.jsonl"
                    write_prefix(path, self.case, prefix)
                    saved = read_prefix(path, self.case)
                    new = replay_prefix(self.case, replay(self.case), saved)
                    self.assertEqual(new[0]["action"], next_action)
                    self.assertEqual(saved + new, reference)

    def test_resumed_swap_waits_for_new_formation_without_reissuing(self):
        reference = list(replay(self.case))
        limit = next(i for i, event in enumerate(reference, 1) if event["action"] == "swap")
        frames = self.case["frames"]
        frames[limit]["board"]["units"] = frames[limit-1]["board"]["units"]
        resumed = replay_prefix(self.case, replay(self.case), reference[:limit])
        self.assertEqual([(e["action"], e["reason"]) for e in resumed[:2]],
                         [("wait", "formation_resample"), ("verified", "formation_verified")])
        self.assertNotIn("swap", [e["action"] for e in resumed])

    def test_changed_history_or_config_rejected(self):
        full = list(replay(self.case))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.jsonl"
            write_prefix(path, self.case, full[:3])
            with self.assertRaises(FileExistsError):
                write_prefix(path, self.case, [])
            saved = read_prefix(path, self.case)
            saved[1]["observation"]["gold"] = -1
            with self.assertRaisesRegex(ValueError, "diverges at frame"):
                replay_prefix(self.case, replay(self.case), saved)
            self.case["config"]["reserve"] += 1
            with self.assertRaisesRegex(ValueError, "different replay configuration"):
                read_prefix(path, self.case)

    def test_truncated_checkpoint_rejected(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.jsonl"
            write_prefix(path, self.case, list(replay(self.case))[:3])
            lines = path.read_text(encoding="utf8").splitlines()
            path.write_text("\n".join(lines[:-1])+"\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "record count"):
                read_prefix(path, self.case)
