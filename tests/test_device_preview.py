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

    def test_capture_evidence_round_trips_without_recording_device_serial(self):
        import json
        from tempfile import TemporaryDirectory

        image = BytesIO()
        Image.new("RGB", (1600, 900)).save(image, "PNG")
        data = image.getvalue()
        run = Mock(return_value=subprocess.CompletedProcess([], 0, data, b""))
        with TemporaryDirectory() as folder:
            output = Path(folder)
            result = next(preview("simulated", 1, adb="adb", runner=run, output=output))
            self.assertEqual((output / result["file"]).read_bytes(), data)
            record = json.loads((output / "observations.jsonl").read_text(encoding="utf8"))
            self.assertEqual(record, dict(result, size=[1600, 900]))
            self.assertNotIn("simulated", str(record))

    def test_phone_shop_and_overlays_use_the_same_preview(self):
        from device_preview import inspect_png

        captures = Path(__file__).resolve().parents[1] / "captures"
        for filename, page in (
            ("1797230153909974000.png", "shop"),
            ("1797230677968402000.png", "confirm"),
            ("1797230054136084000.png", "upgrade_confirm"),
        ):
            with self.subTest(page=page):
                path = captures / filename
                if not path.is_file():
                    self.skipTest("local phone screenshot")
                result = inspect_png(path.read_bytes())
                self.assertEqual(result["page"], page)
                self.assertEqual(result["ownership"], "unknown")
                if page != "shop":
                    self.assertEqual(result["board"]["phase"], "unknown")

    def test_calibrated_squad_frame_identifies_the_ready_button(self):
        from device_preview import inspect_png

        captures = Path(__file__).resolve().parents[1] / "captures"
        path = captures / "1797225912103817000.png"
        if not path.is_file():
            self.skipTest("local squad screenshot")
        result = inspect_png(path.read_bytes())
        self.assertEqual(result["page"], "squad")
        self.assertIs(result["purchase"]["can_ready"], True)
