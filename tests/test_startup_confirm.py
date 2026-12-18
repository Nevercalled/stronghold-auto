import unittest
from unittest.mock import Mock, patch

from startup_confirm import confirm_step, run_startup


def observation(page, size=(2400, 1080)):
    return {"page": page, "size": size, "purchase": {"can_ready": page == "squad"}}


class StartupConfirmTests(unittest.TestCase):
    def test_confirms_alliance_overview_once_before_observing_strategy(self):
        tap = Mock()
        result = confirm_step("info", [observation("info"), observation("unknown"),
                                       observation("strategy")], tap)
        tap.assert_called_once_with(2170, 987)
        self.assertEqual(result["status"], "transition_observed")
        self.assertEqual(len(result["after"]), 2)

    def test_other_page_or_size_never_sends_a_tap(self):
        for frame in (observation("strategy"), observation("info", (1600, 900))):
            with self.subTest(frame=frame):
                tap = Mock()
                self.assertEqual(confirm_step("info", [frame], tap)["status"], "page_mismatch")
                tap.assert_not_called()

    def test_unrecognized_squad_screen_keeps_confirmation_unverified(self):
        tap = Mock()
        result = confirm_step("amiya", [observation("amiya")] + [observation("unknown")] * 4, tap)
        tap.assert_called_once_with(2155, 995)
        self.assertEqual(result["status"], "transition_unverified")


    def test_sequence_sends_each_expected_action_once(self):
        tap = Mock()
        pages = ["solo", "quick", "unknown", "info", "strategy", "amiya", "squad", "shop"]
        frames = [dict(observation(page), frame=i) for i, page in enumerate(pages, 1)]
        reports = list(run_startup(frames, tap))
        self.assertEqual([r["status"] for r in reports], ["transition_observed"] * 6)
        self.assertEqual(tap.call_count, 6)

    def test_sequence_refuses_to_start_on_a_live_shop(self):
        tap = Mock()
        reports = list(run_startup([dict(observation("shop"), frame=1)], tap))
        self.assertEqual(reports[0]["status"], "page_mismatch")
        tap.assert_not_called()

    def test_sequence_can_start_at_the_quick_mode_selection(self):
        tap = Mock()
        pages = ["quick", "info", "strategy", "amiya", "squad", "shop"]
        frames = [dict(observation(page), frame=i) for i, page in enumerate(pages, 1)]
        reports = list(run_startup(frames, tap))
        self.assertEqual([r["status"] for r in reports], ["transition_observed"] * 5)
        self.assertEqual(tap.call_count, 5)
        self.assertEqual(tap.call_args_list[0].args, (2187, 990))


    def test_squad_waits_for_shop_without_tapping_again(self):
        tap = Mock()
        result = confirm_step("squad", [observation("squad"), observation("unknown"),
                                        observation("squad"), observation("shop")], tap)
        self.assertEqual(result["status"], "transition_observed")
        tap.assert_called_once_with(2170, 987)

    def test_squad_never_taps_an_unverified_ready_button(self):
        tap = Mock()
        frame = dict(observation("squad"), purchase={"can_ready": False})
        result = confirm_step("squad", [frame], tap)
        self.assertEqual(result["status"], "squad_ready_button_unverified")
        tap.assert_not_called()

    def test_sequence_waits_through_loading_after_squad_without_another_tap(self):
        tap = Mock()
        pages = ["quick", "info", "strategy", "amiya", "squad", "squad",
                 "unknown", "unknown", "loading", "loading", "loading", "shop"]
        frames = [dict(observation(page), frame=i) for i, page in enumerate(pages, 1)]
        reports = list(run_startup(frames, tap))
        self.assertEqual(reports[-1]["status"], "transition_observed")
        self.assertEqual(reports[-1]["after"][-1]["page"], "shop")
        self.assertEqual(tap.call_count, 5)

    def test_unexpected_page_during_loading_stops_the_sequence(self):
        tap = Mock()
        frames = [observation(page) for page in ("squad", "loading", "solo", "shop")]
        result = confirm_step("squad", frames, tap)
        self.assertEqual(result["status"], "transition_unverified")
        self.assertEqual(result["after"][-1]["page"], "solo")
        self.assertEqual(result["reason"], "unexpected_page")
        tap.assert_called_once()

    def test_duplicate_frame_cannot_verify_an_action(self):
        tap = Mock()
        first = dict(observation("info"), frame=12)
        stale = dict(observation("strategy"), frame=12)
        result = confirm_step("info", [first, stale], tap)
        self.assertEqual(result["status"], "transition_unverified")
        self.assertEqual(result["reason"], "stale_frame")
        tap.assert_called_once()

    def test_reports_squad_wait_once(self):
        tap = Mock()
        update = Mock()
        frames = [observation(page) for page in ("squad", "unknown", "loading", "loading", "shop")]
        result = confirm_step("squad", frames, tap, on_wait=update)
        self.assertEqual(result["status"], "transition_observed")
        update.assert_called_once_with(frames[1])
        tap.assert_called_once()

    def test_recorded_loading_into_shop_replays_without_device_actions(self):
        from pathlib import Path

        from device_preview import inspect_png

        root = Path("build")
        startup = root / "live-fast-restart"
        loading = root / "live-fast-restart-shop/0002.png"
        shop = root / "live-fast-stage-current/0001.png"
        paths = [startup / f"{number:04}.png" for number in range(9, 15)] + [loading, shop]
        if not all(path.is_file() for path in paths):
            self.skipTest("local phone startup and loading sequence")
        frames = [dict(inspect_png(path.read_bytes()), frame=index)
                  for index, path in enumerate(paths, 1)]
        self.assertEqual(frames[-2]["page"], "loading")
        tap = Mock()
        result = confirm_step("squad", frames, tap)
        self.assertEqual(result["status"], "transition_observed")
        self.assertEqual(result["after"][-1]["page"], "shop")
        tap.assert_called_once()


    def test_loading_has_a_deadline_and_still_sends_only_one_input(self):
        tap = Mock()
        with patch("startup_confirm.time.monotonic", side_effect=[0, 0.1, 4, 26]):
            result = confirm_step("squad", [observation("squad"), observation("loading"),
                                            observation("shop")], tap)
        self.assertEqual(result["status"], "transition_unverified")
        self.assertEqual(result["reason"], "loading_timeout")
        tap.assert_called_once()
