"""Pure rules of the camera watcher: no camera, model, sound or network.

Kept apart from watcher.py so they can be tested without ultralytics (tests/test_rules.py).
Boxes are [x1, y1, x2, y2] in pixels; pose keypoints are 17 [x, y, confidence] rows (COCO order).
"""
import json
import math
from datetime import date

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 0, 5, 6, 9, 10


def center_in(box, zone, w, h):
    cx, cy = (box[0] + box[2]) / 2 / w, (box[1] + box[3]) / 2 / h
    return zone[0] <= cx <= zone[2] and zone[1] <= cy <= zone[3]


def held(obj, people, w):
    """An object counts as held when it is near a visible wrist, or inside a person box if no wrists are seen."""
    ox, oy = (obj[0] + obj[2]) / 2, (obj[1] + obj[3]) / 2
    reach = 0.08 * w
    for box, kp in people:
        wrists = [kp[i] for i in (L_WRIST, R_WRIST)] if kp else []
        wrists = [p for p in wrists if p[2] > 0.3]
        if wrists:
            if any(math.hypot(ox - p[0], oy - p[1]) < reach for p in wrists):
                return True
        elif box[0] <= ox <= box[2] and box[1] <= oy <= box[3]:
            return True
    return False


def head_down(kp):
    shoulders = [kp[i] for i in (L_SHOULDER, R_SHOULDER) if kp[i][2] > 0.4]
    if not shoulders:
        return False
    shoulder_y = sum(s[1] for s in shoulders) / len(shoulders)
    nose = kp[NOSE]
    return nose[2] < 0.3 or nose[1] >= shoulder_y - 5


def biggest(people, w, h):
    """(centre x, centre y, height) of the tallest person, as fractions of the frame, or None."""
    if not people:
        return None
    x1, y1, x2, y2 = max((b for b, _ in people), key=lambda b: b[3] - b[1])
    return ((x1 + x2) / 2 / w, (y1 + y2) / 2 / h, (y2 - y1) / h)


def too_close(ref, big, ratio, spot):
    """Someone at least `ratio` as tall as the calibrated person, within `spot` of the calibrated spot."""
    if not (ref and big):
        return False
    cx, cy, hr = big
    return hr >= ref["h"] * ratio and abs(cx - ref["x"]) <= spot and abs(cy - ref["y"]) <= spot


class Day:
    """Daily game minutes, kept on disk so a TV or Mac restart does not reset them."""

    def __init__(self, path, limit, today=date.today):
        self.path = path
        self.limit = limit
        self.clock = today
        self.today, self.used = str(today()), 0.0
        try:
            data = json.loads(path.read_text())
            if data.get("date") == self.today:
                self.used = float(data.get("used_minutes", 0))
        except (OSError, ValueError):
            pass

    def roll(self):
        if str(self.clock()) != self.today:
            self.today, self.used = str(self.clock()), 0.0
            self.save()

    def add(self, minutes):
        self.used = min(self.limit, self.used + minutes)
        self.save()

    def remaining(self):
        return max(0.0, self.limit - self.used)

    def save(self):
        self.path.write_text(json.dumps({"date": self.today, "used_minutes": round(self.used, 2)}))
