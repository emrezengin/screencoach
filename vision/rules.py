"""Pure rules of the camera watcher: no camera, model, sound or network.

Kept apart from watcher.py so they can be tested without ultralytics (tests/test_rules.py).
Boxes are [x1, y1, x2, y2] in pixels; pose keypoints are 17 [x, y, confidence] rows (COCO order).
"""
import json
import math
import os
from datetime import date

NOSE, L_SHOULDER, R_SHOULDER, L_WRIST, R_WRIST = 0, 5, 6, 9, 10


def write_json(path, data):
    """Writes the file in one step (temp file + rename), so a crash or power cut never leaves half a file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data))
    os.replace(tmp, path)


def read_json(path):
    """The file's JSON object, or None when it is missing or unreadable (an unreadable file is reported)."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"{path.name} unreadable, starting fresh: {e}", flush=True)
        return None
    return data if isinstance(data, dict) else None


def pin_problem(status):
    """Log text for an HTTP status that means the TV refused our PIN, else None."""
    if status == 401:
        return "TV refused the PIN (401): SCREENCOACH_PIN in .env must match app/service/pin.txt (tools/set-pin.sh)"
    if status == 429:
        return "TV locked this Mac out after wrong PINs (429); it accepts the right PIN again after 5 minutes"
    return None


class Notice:
    """Turns a problem that repeats every few seconds into two log lines: when it starts and when it is gone."""

    def __init__(self):
        self.current = None

    def update(self, problem):
        """problem: text or None. Returns the line to log, or None when nothing changed."""
        if problem == self.current:
            return None
        before, self.current = self.current, problem
        return problem if problem else f"resolved: {before}"


def game_status_stale(shown, used, limit):
    """True when the TV shows another daily game time than ours (for example after its service restarted)."""
    return not shown or shown.get("used") != used or shown.get("limit") != limit


def screen_limit_reached(used, limit, tv):
    """True when today's screen time (minutes) is used up and the TV shows no countdown, study or time-is-up screen.
    A running countdown is not interrupted; the card comes when it is over. limit 0 = no daily screen limit."""
    return limit > 0 and used >= limit and not (tv.get("end") or tv.get("pomo") or tv.get("finished"))


class PowerOffPlan:
    """When to turn the TV off after a finished countdown that had "turn the TV off" ticked.

    The handled countdown is remembered in a file, so restarting the watcher never turns the TV off again for the
    same countdown (the TV keeps showing the finished screen, and someone may have switched it back on on purpose).
    A failed attempt is retried every RETRY_SECONDS, at most TRIES times.
    """

    TRIES = 3
    RETRY_SECONDS = 60
    ASK_WAIT_MS = 120000  # wait this long for the parent's answer to "finish this match"

    def __init__(self, path, delay_seconds):
        self.path = path
        self.delay_ms = delay_seconds * 1000
        self.rec = read_json(path) or {}

    def due(self, tv, now):
        finished_at = tv.get("finishedAt")
        if not (tv.get("finished") and tv.get("powerOff") and finished_at):
            return False
        server_now = tv.get("serverNow", 0)
        if server_now - finished_at < self.delay_ms:
            return False
        last_round = tv.get("lastRound") or {}
        if last_round.get("status") == "asked" and server_now - last_round.get("at", 0) < self.ASK_WAIT_MS:
            return False
        if self.rec.get("finishedAt") != finished_at:
            return True
        if self.rec.get("done") or self.rec.get("tries", 0) >= self.TRIES:
            return False
        return now - self.rec.get("at", 0) >= self.RETRY_SECONDS

    def record(self, tv, ok, now):
        """Remembers one attempt; returns how many attempts this countdown has had."""
        same = self.rec.get("finishedAt") == tv["finishedAt"]
        tries = (self.rec.get("tries", 0) if same else 0) + 1
        self.rec = {"finishedAt": tv["finishedAt"], "done": bool(ok), "tries": tries, "at": now}
        write_json(self.path, self.rec)
        return tries


class Alerts:
    """Which parent messages went out today, kept in a file so a watcher restart never sends one twice.

    A key names one event ("game_over", "phone:<streak start>", "summary"); the list is cleared every day.
    A message that could not be sent is tried again after RETRY_SECONDS.
    """

    RETRY_SECONDS = 300

    def __init__(self, path, today=date.today):
        self.path, self.clock = path, today
        data = read_json(path) or {}
        self.today = str(today())
        self.sent = set(data.get("sent", [])) if data.get("date") == self.today else set()
        self.failed = {}

    def due(self, key, now):
        if str(self.clock()) != self.today:
            self.today, self.sent, self.failed = str(self.clock()), set(), {}
        return key not in self.sent and now - self.failed.get(key, -self.RETRY_SECONDS) >= self.RETRY_SECONDS

    def record(self, key, ok, now):
        if ok:
            self.sent.add(key)
            self.failed.pop(key, None)
            write_json(self.path, {"date": self.today, "sent": sorted(self.sent)})
        else:
            self.failed[key] = now


class Usage:
    """Today's screen minutes: the TV on in total, and per app on screen. Kept on disk across restarts."""

    def __init__(self, path, today=date.today):
        self.path, self.clock = path, today
        data = read_json(path) or {}
        self.today = str(today())
        same = data.get("date") == self.today
        self.tv = float(data.get("tv", 0)) if same else 0.0
        self.apps = {str(k): float(v) for k, v in data.get("apps", {}).items()} if same else {}

    def roll(self):
        if str(self.clock()) != self.today:
            self.today, self.tv, self.apps = str(self.clock()), 0.0, {}

    def add(self, app, minutes):
        """minutes of TV on; app is the name of the app on screen, or None (TV channel / HDMI)."""
        self.roll()
        self.tv += minutes
        if app:
            self.apps[app] = self.apps.get(app, 0.0) + minutes
        write_json(self.path, {"date": self.today, "tv": round(self.tv, 2),
                               "apps": {k: round(v, 2) for k, v in self.apps.items()}})

    def top(self, n=3):
        """The n apps used longest today, at least one minute each: [(name, minutes), ...]."""
        return [(k, v) for k, v in sorted(self.apps.items(), key=lambda kv: -kv[1]) if v >= 1][:n]


def past(clock, hhmm):
    """True when the local time (time.struct_time) is at or after "HH:MM"."""
    hour, minute = (int(x) for x in hhmm.split(":"))
    return (clock.tm_hour, clock.tm_min) >= (hour, minute)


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
        data = read_json(path) or {}
        if data.get("date") == self.today:
            try:
                self.used = float(data.get("used_minutes", 0))
            except (TypeError, ValueError):
                print(f"{path.name}: bad used_minutes, starting from 0", flush=True)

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
        write_json(self.path, {"date": self.today, "used_minutes": round(self.used, 2)})
