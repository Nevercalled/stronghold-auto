from contextlib import redirect_stderr
from io import StringIO
import unittest
from unittest.mock import Mock, patch
from play import buy, decide

LABELS = ["极速模拟", "刷新", "收起", "休息一下"]
FOUR = ([5, 2, 1, None, 3, 2, 1], ["源石溶剂", "", "镜匠", "摆渡人"], LABELS)
FIVE = ([5, 2, None, 1, None, 3, 2, 1], ["", *FOUR[1]], LABELS)


class PurchaseTest(unittest.TestCase):
    def test_priority_and_reserve(self):
        for frame in (FOUR, FIVE):
            targets = ["镜匠", "摆渡人"]
            self.assertEqual(decide(frame, frame, targets, 2), len(frame[1])-2)
            self.assertEqual(decide(frame, frame, targets, 3), len(frame[1])-1)
            with self.assertRaises(RuntimeError):
                decide(frame, frame, targets, 4)

    def test_unstable_or_obscured(self):
        for frame in (FOUR, (FIVE[0], FIVE[1], LABELS+["确认升级"]),
                      ([None, *FIVE[0][1:]], FIVE[1], LABELS)):
            with self.assertRaises(RuntimeError):
                decide(FIVE, frame, ["镜匠"], 0)

    @patch("play.snapshot")
    def test_wrong_confirmation(self, snapshot):
        phone = Mock()
        snapshot.side_effect = [FOUR, FOUR, FOUR]
        with self.assertRaisesRegex(RuntimeError, "确认页"):
            buy(phone, ["镜匠"])
        phone.act.assert_called_once_with("tap", 1761, 920)

    @patch("play.snapshot")
    def test_missing_text_is_not_empty(self, snapshot):
        phone = Mock()
        confirm = (FOUR[0], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        after = ([2, 2, 1, None, None, 2, 1], ["源石溶剂", "", None, "摆渡人"], LABELS)
        snapshot.side_effect = [FOUR, FOUR, confirm, after]
        with self.assertRaisesRegex(RuntimeError, "成交待核实"):
            buy(phone, ["镜匠"])
        self.assertEqual(phone.act.call_count, 2)

    @patch("play.snapshot")
    def test_synthetic_purchase_replay(self, snapshot):
        from play import Replay
        confirm = (FOUR[0], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        after = ([2, 2, 1, None, None, 2, 1], ["源石溶剂", "", "", "摆渡人"], LABELS)
        snapshot.side_effect = [FOUR, FOUR, confirm, after]
        paths = ["first.png", "second.png", "confirm.png", "after.png"]
        timing = StringIO()
        with redirect_stderr(timing):
            receipt = buy(Replay(paths), ["镜匠"], reserve=2, timing=True)
        self.assertEqual(receipt, "after.png")
        self.assertEqual([c.args[0] for c in snapshot.call_args_list], paths)
        stages = [line.split()[1] for line in timing.getvalue().splitlines()]
        self.assertEqual(stages.count("shop_ocr"), 4)
        self.assertEqual(stages.count("cpp_decision"), 4)

    @patch("play.snapshot")
    def test_changed_other_price_prevents_claiming_payment(self, snapshot):
        phone = Mock()
        confirm = (FOUR[0], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        after = ([2, 2, 1, None, None, 1, 1], ["源石溶剂", "", "", "摆渡人"], LABELS)
        snapshot.side_effect = [FOUR, FOUR, confirm, after]
        with self.assertRaisesRegex(RuntimeError, "成交待核实"):
            buy(phone, ["镜匠"])
        self.assertEqual(phone.act.call_count, 2)

    def test_unknown_slot_is_never_treated_as_empty(self):
        frame = (FOUR[0], ["源石溶剂", None, "镜匠", "摆渡人"], LABELS)
        with self.assertRaises(RuntimeError):
            decide(frame, frame, ["镜匠"], 0)

    def test_local_ocr_restores_card_coordinates_and_keeps_price_rows(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from PIL import Image

        from shop_screen import SHOP_TEXT_REGIONS, TEXT_PADDING, local_text_ocr

        with TemporaryDirectory() as directory:
            path = Path(directory) / "original.png"
            sheet = Path(directory) / "digits.png"
            Image.new("RGB", (2400, 1080)).save(path)

            def recognize(montage, numeric):
                self.assertEqual(numeric, sheet)
                with Image.open(montage) as image:
                    width, height = image.size
                y_before = TEXT_PADDING + sum(
                    3 * (y1 - y0) + TEXT_PADDING for _, y0, _, y1 in SHOP_TEXT_REGIONS[:-1])
                x = (TEXT_PADDING + 3 * (650 - 300)) / width
                y = (y_before + 3 * (338 - 310)) / height
                return f"0 {x} {y} 镜匠\n0 0 0 边距\n1 0.5 0.3125 2\n"

            text, digits = local_text_ocr(recognize)(path, sheet).splitlines()
            _, x, y, word = text.split(" ", 3)
            self.assertAlmostEqual(float(x) * 800, 650)
            self.assertAlmostEqual(float(y) * 360, 338)
            self.assertEqual(word, "镜匠")
            self.assertEqual(digits, "1 0.5 0.3125 2")

    @patch("play.snapshot")
    def test_delayed_payment_reads_another_frame_without_repeating_the_tap(self, snapshot):
        phone = Mock()
        detail = (FOUR[0], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        paid = ([2, 2, 1, None, None, 2, 1], ["源石溶剂", "", "", "摆渡人"], LABELS)
        snapshot.side_effect = [FOUR, FOUR, detail, detail, paid]
        buy(phone, ["镜匠"])
        self.assertEqual(phone.act.call_count, 2)
        self.assertEqual(phone.capture.call_count, 3)

    @patch("play.snapshot")
    def test_other_slot_unreadable_on_confirmation_blocks_payment(self, snapshot):
        phone = Mock()
        detail = (FOUR[0], ["源石溶剂", "", "确认购买", None], ["镜匠"])
        snapshot.side_effect = [FOUR, FOUR, detail]
        with self.assertRaisesRegex(RuntimeError, "确认页"):
            buy(phone, ["镜匠"])
        phone.act.assert_called_once_with("tap", 1761, 920)

    @patch("play.snapshot")
    def test_incomplete_confirmation_can_recover_with_one_read(self, snapshot):
        phone = Mock()
        partial = (FOUR[0], ["源石溶剂", "", "确认购买", None], ["镜匠"])
        detail = (FOUR[0], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        paid = ([2, 2, 1, None, None, 2, 1], ["源石溶剂", "", "", "摆渡人"], LABELS)
        snapshot.side_effect = [FOUR, FOUR, partial, detail, paid]
        buy(phone, ["镜匠"])
        self.assertEqual(phone.act.call_count, 2)
        self.assertEqual(phone.capture.call_count, 3)

    @patch("play.snapshot")
    def test_changed_other_price_on_confirmation_blocks_payment(self, snapshot):
        phone = Mock()
        detail = ([5, 2, 1, None, 3, 3, 1], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        snapshot.side_effect = [FOUR, FOUR, detail]
        with self.assertRaisesRegex(RuntimeError, "确认页"):
            buy(phone, ["镜匠"])
        phone.act.assert_called_once()

    @patch("play.snapshot")
    def test_two_lagged_confirmation_frames_never_repeat_payment(self, snapshot):
        phone = Mock()
        detail = (FOUR[0], ["源石溶剂", "", "确认购买", "摆渡人"], ["镜匠"])
        paid = ([2, 2, 1, None, None, 2, 1], ["源石溶剂", "", "", "摆渡人"], LABELS)
        snapshot.side_effect = [FOUR, FOUR, detail, detail, detail, paid]
        buy(phone, ["镜匠"])
        self.assertEqual(phone.act.call_count, 2)
        self.assertEqual(phone.capture.call_count, 4)
