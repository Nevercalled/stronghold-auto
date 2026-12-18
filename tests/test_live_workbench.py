import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from live_workbench import foreground_package, observe, records_from_files, save_record


GAME = "com.hypergryph.arknights"
GAME_ACTIVITY = f"topResumedActivity=ActivityRecord{{e12 u0 {GAME}/.GameActivity t4}}".encode()
HOME_ACTIVITY = b"topResumedActivity=ActivityRecord{e33 u0 com.android.launcher3/.Launcher t6}"


def response(data):
    return subprocess.CompletedProcess([], 0, stdout=data)


class LiveWorkbenchTests(unittest.TestCase):
    def test_foreground_prefers_top_resumed_and_supports_older_output(self):
        older = f"mResumedActivity: ActivityRecord{{e12 u0 {GAME}/.GameActivity t4}}"
        self.assertEqual(foreground_package(older), GAME)
        self.assertEqual(foreground_package(f"{older}\n{HOME_ACTIVITY.decode()}"), "com.android.launcher3")

    def test_home_does_not_capture(self):
        run = Mock(return_value=response(HOME_ACTIVITY))
        inspect = Mock()
        self.assertEqual(observe(["adb"], GAME, 1, run=run, inspect=inspect), {"status": "waiting"})
        self.assertEqual(run.call_count, 1)
        inspect.assert_not_called()

    def test_game_frame_is_recognized_using_only_read_commands(self):
        run = Mock(side_effect=map(response, [GAME_ACTIVITY, b"png", GAME_ACTIVITY]))
        inspect = Mock(return_value={"page": "shop", "purchase": {"gold": 6}})
        state = observe(["adb", "-s", "serial"], GAME, 9, run=run, inspect=inspect)
        self.assertEqual(state["status"], "active")
        self.assertEqual(state["record"]["frame"], 9)
        self.assertEqual(state["record"]["purchase"]["gold"], 6)
        inspect.assert_called_once_with(b"png")
        self.assertEqual([call.args[0][3:] for call in run.call_args_list], [
            ["shell", "dumpsys", "activity", "activities"], ["exec-out", "screencap", "-p"],
            ["shell", "dumpsys", "activity", "activities"]])

    def test_switching_away_discards_frame(self):
        run = Mock(side_effect=map(response, [GAME_ACTIVITY, b"png", HOME_ACTIVITY]))
        self.assertEqual(observe(["adb"], GAME, 1, run=run, inspect=Mock()), {"status": "waiting"})


    def test_offline_replay_requires_two_distinct_files(self):
        observation = {"page": "shop", "size": (2400, 1080), "board": {},
                       "purchase": {"page": "shop", "gold": 2, "slots": [{"name": "角峰", "cost": 2}]}}
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            save_record(folder, dict(observation, frame=1), b"first")
            save_record(folder, dict(observation, frame=2), b"second")
            lines = [json.loads(line) for line in (folder / "observations.jsonl").read_text().splitlines()]
            paths = [folder / line["file"] for line in lines]
            self.assertEqual([p.read_bytes() for p in paths], [b"first", b"second"])
            with patch("live_workbench.recognize_frame", side_effect=lambda *_: dict(observation)):
                first, second = records_from_files(paths)
                self.assertEqual(first["advice"], {})
                self.assertEqual(second["advice"]["purchases"][0]["name"], "角峰")
            with self.assertRaises(ValueError):
                list(records_from_files([paths[0], paths[0]]))
