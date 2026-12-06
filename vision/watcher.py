"""Uyku Vakti study watcher.

Runs on the Mac next to go2rtc. During a Pomodoro *work* block on the TV it grabs one camera frame every few
seconds, looks for the children at the desk with a YOLO pose model and for phones with a YOLO detection model,
and sends a warning to the TV (POST /api/nudge) when:

  absent  fewer children than expected at the desk for ABSENT_SECONDS
  phone   a phone next to a child in most recent frames
  sleep   a child's head stays down (nose at or below shoulder level) for SLEEP_SECONDS

Frames are processed in memory only. Nothing is stored unless --debug is given, which saves annotated frames
to vision/snapshots/ (git-ignored) for checking the camera angle. Outside work blocks the camera is not read.

Settings come from vision/.env (see .env.example) or the environment.
"""

import argparse
import io
import os
import sys
import time
from collections import deque
from pathlib import Path

import requests
from PIL import Image
from ultralytics import YOLO

HERE = Path(__file__).resolve().parent
PERSON, PHONE = 0, 67  # COCO class ids
NOSE, L_SHOULDER, R_SHOULDER = 0, 5, 6


def load_env(path):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


load_env(HERE / ".env")
TV_URL = os.environ.get("TV_URL", "http://TV_IP:8899").rstrip("/")
FRAME_URL = os.environ.get("FRAME_URL", "http://127.0.0.1:1984/api/frame.jpeg?src=calisma")
EXPECTED = int(os.environ.get("EXPECTED_CHILDREN", "1"))
# Desk zone as fractions of the frame: x1,y1,x2,y2. A child counts when the centre of their box is inside.
DESK = tuple(float(v) for v in os.environ.get("DESK_ZONE", "0,0,1,1").split(","))
INTERVAL = float(os.environ.get("INTERVAL_SECONDS", "4"))
ABSENT_SECONDS = float(os.environ.get("ABSENT_SECONDS", "90"))
SLEEP_SECONDS = float(os.environ.get("SLEEP_SECONDS", "180"))
COOLDOWN_SECONDS = float(os.environ.get("COOLDOWN_SECONDS", "180"))
PHONE_CONF = float(os.environ.get("PHONE_CONFIDENCE", "0.35"))
PERSON_CONF = float(os.environ.get("PERSON_CONFIDENCE", "0.45"))


def in_desk(box, w, h):
    cx, cy = (box[0] + box[2]) / 2 / w, (box[1] + box[3]) / 2 / h
    return DESK[0] <= cx <= DESK[2] and DESK[1] <= cy <= DESK[3]


def near(a, b, pad):
    return not (a[2] < b[0] - pad or a[0] > b[2] + pad or a[3] < b[1] - pad or a[1] > b[3] + pad)


def head_down(kp):
    """kp: 17x3 array (x, y, conf). True when the nose is at or below the shoulder line."""
    shoulders = [kp[i] for i in (L_SHOULDER, R_SHOULDER) if kp[i][2] > 0.4]
    if not shoulders:
        return False
    shoulder_y = sum(s[1] for s in shoulders) / len(shoulders)
    nose = kp[NOSE]
    if nose[2] < 0.3:
        return True  # face hidden (resting on the arms) while the shoulders are visible
    return nose[1] >= shoulder_y - 5


class Watcher:
    def __init__(self, debug=False):
        self.pose = YOLO(str(HERE / "yolo11n-pose.pt"))
        self.det = YOLO(str(HERE / "yolo11n.pt"))
        self.debug = debug
        self.absent_since = None
        self.down_since = None
        self.phone_hits = deque(maxlen=3)
        self.last_sent = {}

    def analyse(self, image):
        w, h = image.size
        pose = self.pose(image, conf=PERSON_CONF, verbose=False)[0]
        det = self.det(image, conf=PHONE_CONF, classes=[PHONE], verbose=False)[0]
        people = []
        if pose.boxes is not None and len(pose.boxes):
            boxes = pose.boxes.xyxy.tolist()
            kps = pose.keypoints.data.tolist() if pose.keypoints is not None else [None] * len(boxes)
            for box, kp in zip(boxes, kps):
                if in_desk(box, w, h):
                    people.append((box, kp))
        phones = det.boxes.xyxy.tolist() if det.boxes is not None else []
        phone_near = any(near(p, person[0], 0.05 * w) for p in phones for person in people)
        down = any(kp is not None and head_down(kp) for _, kp in people)
        if self.debug:
            self.save_debug(pose, det)
        return len(people), phone_near, down

    def save_debug(self, pose, det):
        out = HERE / "snapshots"
        out.mkdir(exist_ok=True)
        stamp = time.strftime("%H%M%S")
        Image.fromarray(pose.plot()[..., ::-1]).save(out / f"{stamp}-pose.jpg")
        Image.fromarray(det.plot()[..., ::-1]).save(out / f"{stamp}-phone.jpg")

    def decide(self, count, phone, down, now):
        alerts = []
        self.absent_since = (self.absent_since or now) if count < EXPECTED else None
        if self.absent_since and now - self.absent_since >= ABSENT_SECONDS:
            alerts.append("absent")
        self.phone_hits.append(phone)
        if sum(self.phone_hits) >= 2:
            alerts.append("phone")
        self.down_since = (self.down_since or now) if down else None
        if self.down_since and now - self.down_since >= SLEEP_SECONDS:
            alerts.append("sleep")
        return [a for a in alerts if now - self.last_sent.get(a, 0) >= COOLDOWN_SECONDS]

    def reset(self):
        self.absent_since = self.down_since = None
        self.phone_hits.clear()


def tv_phase():
    try:
        return requests.get(TV_URL + "/api/state", timeout=5).json().get("phase", "")
    except (requests.RequestException, ValueError):
        return ""


def grab():
    r = requests.get(FRAME_URL, timeout=20)
    r.raise_for_status()
    return Image.open(io.BytesIO(r.content)).convert("RGB")


def run(args):
    w = Watcher(debug=args.debug)
    if args.image:
        print("children, phone, head down:", w.analyse(Image.open(args.image).convert("RGB")))
        return
    print(f"watching: TV {TV_URL}, {EXPECTED} child(ren), desk zone {DESK}", flush=True)
    while True:
        if tv_phase() != "work":
            w.reset()
            time.sleep(10)  # not a study block: the camera is not read
            continue
        try:
            count, phone, down = w.analyse(grab())
        except (requests.RequestException, OSError) as e:
            print("frame error:", e, flush=True)
            time.sleep(INTERVAL)
            continue
        now = time.time()
        for kind in w.decide(count, phone, down, now):
            try:
                r = requests.post(TV_URL + "/api/nudge", json={"kind": kind}, timeout=5).json()
                if r.get("shown"):
                    w.last_sent[kind] = now
                print(time.strftime("%H:%M:%S"), "warning:", kind, r, flush=True)
            except (requests.RequestException, ValueError) as e:
                print("TV error:", e, flush=True)
        if args.verbose:
            print(time.strftime("%H:%M:%S"), f"children={count} phone={phone} head_down={down}", flush=True)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", help="analyse one image file and exit")
    parser.add_argument("--debug", action="store_true", help="save annotated frames to vision/snapshots/")
    parser.add_argument("--verbose", action="store_true", help="print every check")
    try:
        run(parser.parse_args())
    except KeyboardInterrupt:
        sys.exit(0)
