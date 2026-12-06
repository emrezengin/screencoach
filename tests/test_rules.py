"""Tests for the camera watcher's pure rules (vision/rules.py). Run: python3 -m unittest discover -s tests"""
import json
import sys
import tempfile
import unittest
from datetime import date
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


if __name__ == "__main__":
    unittest.main()
