"""Tests for the camera watcher's pure rules (vision/rules.py). Run: python3 -m unittest discover -s tests"""
import json
import sys
import tempfile
import unittest
from datetime import date
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "vision"))
import rules  # noqa: E402  (needs the path above; no camera, model or network)


def keypoints(**points):
    """17 COCO keypoints, all invisible except the given ones: name=(x, y, confidence)."""
    kp = [[0.0, 0.0, 0.0] for _ in range(17)]
    index = {"nose": rules.NOSE, "l_shoulder": rules.L_SHOULDER, "r_shoulder": rules.R_SHOULDER,
             "l_wrist": rules.L_WRIST, "r_wrist": rules.R_WRIST}
    for name, value in points.items():
        kp[index[name]] = list(value)
    return kp


class DayTest(unittest.TestCase):
    """Daily game budget (GAME_LIMIT_MINUTES), kept in state.json."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "state.json"
        self.today = date(2026, 12, 6)

    def tearDown(self):
        self.dir.cleanup()

    def day(self):
        return rules.Day(self.path, 60, today=lambda: self.today)

    def test_new_day_starts_at_zero(self):
        d = self.day()
        self.assertEqual(d.used, 0)
        self.assertEqual(d.remaining(), 60)

    def test_minutes_are_saved_and_survive_a_restart(self):
        self.day().add(25)
        self.assertEqual(json.loads(self.path.read_text()), {"date": "2026-12-06", "used_minutes": 25})
        self.assertEqual(self.day().remaining(), 35)

    def test_budget_cannot_go_over_the_limit(self):
        d = self.day()
        d.add(50)
        d.add(30)
        self.assertEqual(d.used, 60)
        self.assertEqual(d.remaining(), 0)

    def test_budget_resets_at_midnight(self):
        d = self.day()
        d.add(60)
        self.today = date(2026, 12, 7)
        d.roll()
        self.assertEqual(d.remaining(), 60)
        self.assertEqual(json.loads(self.path.read_text())["date"], "2026-12-07")

    def test_yesterdays_file_is_not_counted(self):
        self.path.write_text(json.dumps({"date": "2026-12-05", "used_minutes": 60}))
        self.assertEqual(self.day().remaining(), 60)

    def test_unreadable_file_starts_at_zero(self):
        self.path.write_text("{bozuk")
        self.assertEqual(self.day().used, 0)


class FileTest(unittest.TestCase):
    """state.json / near.json / power.json are never left half-written."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "state.json"

    def tearDown(self):
        self.dir.cleanup()

    def test_write_leaves_no_temp_file(self):
        rules.write_json(self.path, {"a": 1})
        self.assertEqual(rules.read_json(self.path), {"a": 1})
        self.assertEqual([p.name for p in Path(self.dir.name).iterdir()], ["state.json"])

    def test_a_crash_while_writing_keeps_the_old_file(self):
        rules.write_json(self.path, {"used_minutes": 45})
        with mock.patch("rules.os.replace", side_effect=OSError("power cut")):
            with self.assertRaises(OSError):
                rules.write_json(self.path, {"used_minutes": 0})
        self.assertEqual(rules.read_json(self.path), {"used_minutes": 45})

    def test_missing_or_broken_file_reads_as_none(self):
        self.assertIsNone(rules.read_json(self.path))
        self.path.write_text("{bozuk")
        with mock.patch("builtins.print") as said:
            self.assertIsNone(rules.read_json(self.path))
        self.assertIn("unreadable", said.call_args[0][0], "a broken file is reported, not silently reset")
        self.path.write_text("[1, 2]")
        self.assertIsNone(rules.read_json(self.path))


class PinTest(unittest.TestCase):
    def test_refused_pin_is_named(self):
        self.assertIn("401", rules.pin_problem(401))
        self.assertIn("429", rules.pin_problem(429))
        self.assertIsNone(rules.pin_problem(200))
        self.assertIsNone(rules.pin_problem(404))

    def test_a_repeating_problem_is_logged_once_and_once_when_gone(self):
        n = rules.Notice()
        self.assertIsNone(n.update(None))
        self.assertEqual(n.update("pin"), "pin")
        self.assertIsNone(n.update("pin"))
        self.assertIsNone(n.update("pin"))
        self.assertEqual(n.update(None), "resolved: pin")
        self.assertIsNone(n.update(None))


class GameStatusTest(unittest.TestCase):
    def test_resent_when_the_tv_forgot_or_differs(self):
        self.assertTrue(rules.game_status_stale(None, 20, 60), "TV service restarted")
        self.assertTrue(rules.game_status_stale({"used": 19, "limit": 60}, 20, 60))
        self.assertFalse(rules.game_status_stale({"used": 20, "limit": 60}, 20, 60.0))


class ScreenLimitTest(unittest.TestCase):
    """Daily screen time limit (SCREEN_LIMIT_MINUTES): the card comes only on an idle TV."""

    IDLE = {"end": 0, "pomo": None, "finished": False}

    def test_reached_on_an_idle_tv(self):
        self.assertTrue(rules.screen_limit_reached(120, 120, self.IDLE))
        self.assertFalse(rules.screen_limit_reached(119.9, 120, self.IDLE))

    def test_no_limit_means_never(self):
        self.assertFalse(rules.screen_limit_reached(500, 0, self.IDLE))

    def test_waits_for_a_running_countdown_study_or_time_is_up_screen(self):
        for busy in ({"end": 123}, {"pomo": {"done": False}}, {"finished": True}):
            self.assertFalse(rules.screen_limit_reached(200, 120, {**self.IDLE, **busy}), busy)


class PowerOffPlanTest(unittest.TestCase):
    """The watcher turns the TV off after a finished countdown, once, even across restarts."""

    FINISHED = 1_000_000

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "power.json"

    def tearDown(self):
        self.dir.cleanup()

    def plan(self):
        return rules.PowerOffPlan(self.path, 60)  # a new plan = a restarted watcher

    def tv(self, after_s=61, **extra):
        state = {"finished": True, "powerOff": True, "finishedAt": self.FINISHED,
                 "serverNow": self.FINISHED + after_s * 1000}
        state.update(extra)
        return state

    def test_only_for_a_finished_countdown_with_power_off_ticked(self):
        p = self.plan()
        self.assertFalse(p.due(self.tv(finished=False), 0))
        self.assertFalse(p.due(self.tv(powerOff=False), 0))
        self.assertFalse(p.due({}, 0))

    def test_waits_for_the_delay(self):
        p = self.plan()
        self.assertFalse(p.due(self.tv(after_s=59), 0))
        self.assertTrue(p.due(self.tv(after_s=61), 0))

    def test_waits_for_the_answer_to_finish_this_match(self):
        p = self.plan()
        asked = {"status": "asked", "at": self.FINISHED + 50_000}
        self.assertFalse(p.due(self.tv(after_s=61, lastRound=asked), 0))
        self.assertTrue(p.due(self.tv(after_s=171, lastRound=asked), 0))

    def test_a_restart_does_not_turn_the_tv_off_again(self):
        p = self.plan()
        self.assertTrue(p.due(self.tv(), 100))
        p.record(self.tv(), True, 100)
        self.assertFalse(p.due(self.tv(after_s=600), 700))
        self.assertFalse(self.plan().due(self.tv(after_s=3600), 4000), "same countdown after a restart")

    def test_a_failed_attempt_is_retried_every_minute_at_most_three_times(self):
        p = self.plan()
        self.assertEqual(p.record(self.tv(), False, 100), 1)
        self.assertFalse(p.due(self.tv(), 130))
        self.assertTrue(self.plan().due(self.tv(), 160), "retry also survives a restart")
        p = self.plan()
        p.record(self.tv(), False, 160)
        self.assertEqual(p.record(self.tv(), False, 220), 3)
        self.assertFalse(self.plan().due(self.tv(), 10_000))

    def test_a_new_countdown_is_handled_again(self):
        p = self.plan()
        p.record(self.tv(), True, 100)
        later = {"finished": True, "powerOff": True, "finishedAt": self.FINISHED + 86_400_000,
                 "serverNow": self.FINISHED + 86_400_000 + 61_000}
        self.assertTrue(self.plan().due(later, 90_000))


class TooCloseTest(unittest.TestCase):
    """Near-the-screen threshold: NEAR_RATIO of the calibrated height, within NEAR_SPOT of the spot."""

    REF = {"x": 0.5, "y": 0.6, "h": 0.8}

    def test_no_calibration_or_nobody_is_never_close(self):
        self.assertFalse(rules.too_close(None, (0.5, 0.6, 0.9), 0.85, 0.2))
        self.assertFalse(rules.too_close(self.REF, None, 0.85, 0.2))

    def test_same_spot_and_tall_enough_is_close(self):
        self.assertTrue(rules.too_close(self.REF, (0.5, 0.6, 0.8), 0.85, 0.2))
        self.assertTrue(rules.too_close(self.REF, (0.65, 0.45, 0.68), 0.85, 0.2), "edge of the spot, ratio met")

    def test_smaller_means_further_away(self):
        self.assertFalse(rules.too_close(self.REF, (0.5, 0.6, 0.6), 0.85, 0.2))

    def test_somewhere_else_in_the_room_is_not_close(self):
        self.assertFalse(rules.too_close(self.REF, (0.9, 0.6, 0.9), 0.85, 0.2))
        self.assertFalse(rules.too_close(self.REF, (0.5, 0.1, 0.9), 0.85, 0.2))


class HeldTest(unittest.TestCase):
    """Phone or controller counts only when it is in someone's hand."""

    W = 1000
    PERSON = [100, 100, 400, 900]

    def test_object_next_to_a_wrist_is_held(self):
        people = [(self.PERSON, keypoints(l_wrist=(300, 500, 0.9)))]
        self.assertTrue(rules.held([280, 480, 320, 520], people, self.W))

    def test_object_far_from_the_wrists_is_not_held(self):
        people = [(self.PERSON, keypoints(l_wrist=(300, 500, 0.9)))]
        self.assertFalse(rules.held([700, 100, 760, 160], people, self.W))
        self.assertFalse(rules.held([300, 700, 340, 740], people, self.W), "inside the box but away from the hand")

    def test_without_visible_wrists_the_person_box_decides(self):
        people = [(self.PERSON, keypoints(l_wrist=(300, 500, 0.1)))]
        self.assertTrue(rules.held([200, 600, 240, 640], people, self.W))
        self.assertFalse(rules.held([700, 600, 740, 640], people, self.W))


class DeskTest(unittest.TestCase):
    def test_head_on_the_desk(self):
        down = keypoints(nose=(300, 420, 0.9), l_shoulder=(250, 400, 0.9), r_shoulder=(350, 400, 0.9))
        up = keypoints(nose=(300, 300, 0.9), l_shoulder=(250, 400, 0.9), r_shoulder=(350, 400, 0.9))
        hidden = keypoints(nose=(0, 0, 0.1), l_shoulder=(250, 400, 0.9))
        self.assertTrue(rules.head_down(down))
        self.assertFalse(rules.head_down(up))
        self.assertTrue(rules.head_down(hidden), "face not visible above the shoulders")
        self.assertFalse(rules.head_down(keypoints()), "no shoulders, no decision")

    def test_desk_zone_uses_the_box_centre(self):
        self.assertTrue(rules.center_in([0, 0, 400, 400], (0, 0, 0.5, 0.5), 1000, 1000))
        self.assertFalse(rules.center_in([600, 600, 900, 900], (0, 0, 0.5, 0.5), 1000, 1000))

    def test_biggest_person(self):
        self.assertIsNone(rules.biggest([], 1000, 500))
        small, tall = ([0, 0, 100, 100], None), ([400, 100, 600, 500], None)
        self.assertEqual(rules.biggest([small, tall], 1000, 500), (0.5, 0.6, 0.8))


class AlertsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "alerts.json"
        self.day = date(2026, 12, 7)

    def tearDown(self):
        self.dir.cleanup()

    def alerts(self):
        return rules.Alerts(self.path, today=lambda: self.day)

    def test_one_message_per_event_also_after_a_restart(self):
        a = self.alerts()
        self.assertTrue(a.due("game_over", 0))
        a.record("game_over", True, 0)
        self.assertFalse(a.due("game_over", 10))
        self.assertFalse(self.alerts().due("game_over", 20), "watcher restarted: not sent again")
        self.assertTrue(self.alerts().due("phone:1000", 20), "another event is still sent")
        self.assertEqual(json.loads(self.path.read_text()), {"date": "2026-12-07", "sent": ["game_over"]})

    def test_failed_message_is_retried_after_five_minutes(self):
        a = self.alerts()
        a.record("summary", False, 100)
        self.assertFalse(a.due("summary", 100 + 299))
        self.assertTrue(a.due("summary", 100 + 300))
        self.assertFalse(self.path.exists(), "a failure is not written as sent")

    def test_new_day_starts_empty(self):
        a = self.alerts()
        a.record("game_over", True, 0)
        self.day = date(2026, 12, 8)
        self.assertTrue(a.due("game_over", 10), "same process, next day")
        self.assertTrue(self.alerts().due("game_over", 10), "file from yesterday is ignored")

    def test_screen_minutes_per_app_kept_across_restart_and_reset_next_day(self):
        path = Path(self.dir.name) / "usage.json"
        u = rules.Usage(path, today=lambda: self.day)
        u.add("YouTube", 30)
        u.add(None, 10)  # TV channel or HDMI
        u.add("Netflix", 0.5)
        u.add("YouTube", 5)
        again = rules.Usage(path, today=lambda: self.day)
        self.assertEqual((again.tv, again.apps["YouTube"]), (45.5, 35.0))
        self.assertEqual(again.top(), [("YouTube", 35.0)], "less than a minute is left out")
        self.day = date(2026, 12, 8)
        again.roll()
        self.assertEqual((again.tv, again.apps), (0.0, {}))
        self.assertEqual(rules.Usage(path, today=lambda: self.day).tv, 0.0, "yesterday's file is not today's")

    def test_summary_time(self):
        import time
        at = lambda h, m: time.struct_time((2026, 12, 7, h, m, 0, 0, 341, -1))  # noqa: E731
        self.assertFalse(rules.past(at(20, 59), "21:00"))
        self.assertTrue(rules.past(at(21, 0), "21:00"))
        self.assertTrue(rules.past(at(23, 30), "21:00"))
        self.assertFalse(rules.past(at(9, 5), "21:00"))


if __name__ == "__main__":
    unittest.main()
