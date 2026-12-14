from io import BytesIO
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock

from PIL import Image

from device_preview import preview


class DevicePreviewTests(unittest.TestCase):
    def test_capture_without_touch_transport(self):
        image = BytesIO()
        Image.new("RGB", (1600, 900)).save(image, "PNG")
        run = Mock(return_value=subprocess.CompletedProcess([], 0, image.getvalue(), b""))
        results = list(preview("simulated", 2, adb="adb", runner=run))
        self.assertEqual([r["frame"] for r in results], [1, 2])
        self.assertEqual(results[0]["size"], (1600, 900))
        self.assertEqual(results[0]["page"], "unknown")
        self.assertEqual(results[0]["ownership"], "unknown")
        for call in run.call_args_list:
            self.assertEqual(call.args[0], ["adb", "-s", "simulated", "exec-out", "screencap", "-p"])

    def test_corrupt_screenshot_is_reported(self):
        run = Mock(return_value=subprocess.CompletedProcess([], 0, b"garbage", b""))
        with self.assertRaises(ValueError):
            list(preview("simulated", 1, adb="adb", runner=run))

    def test_recorded_shop_preserves_pixels(self):
        path = Path(__file__).resolve().parents[1] / "captures/1797249498797208500.png"
        if not path.is_file():
            self.skipTest("local shop screenshot")
        run = Mock(return_value=subprocess.CompletedProcess([], 0, path.read_bytes(), b""))
        observation = next(preview("simulated", 1, adb="adb", runner=run))
        self.assertEqual(observation["purchase"]["gold"], "6")
        self.assertEqual(observation["board"]["remaining"], 8)
        self.assertEqual(observation["ownership"], "unknown")
