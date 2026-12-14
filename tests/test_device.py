import base64
import unittest
from unittest.mock import patch

import device


class DeviceTest(unittest.TestCase):
    def test_capture_integrity(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
            "+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        self.assertEqual(device.png_size(png), (1, 1))
        for bad in (b"offline", png[:-1], png[:25] + b"X" + png[26:]):
            with self.assertRaises(ValueError):
                device.png_size(bad)

    @patch("device.adb_path", return_value="adb")
    @patch("device.subprocess.run")
    def test_input(self, run, path):
        for command, coords in [("tap", ["12", "25"]), ("swipe", ["1", "2", "5", "8"])]:
            with patch("sys.argv", ["device.py", "-s", "demo", command, *coords]):
                device.main()
            expected = ["adb", "-s", "demo", "shell", "input", command, *coords]
            if command == "swipe":
                expected.append("350")
            self.assertEqual(run.call_args.args[0], expected)
