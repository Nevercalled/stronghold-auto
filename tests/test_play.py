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
        buy(Replay(paths), ["镜匠"], reserve=2)
        self.assertEqual([c.args[0] for c in snapshot.call_args_list], paths)
