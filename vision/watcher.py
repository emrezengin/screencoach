"""ScreenCoach camera watcher.

Runs on the Mac next to go2rtc, reads one camera frame every few seconds and applies these rules:

  sofa phone   a child holds a phone for PHONE_MINUTES (short gaps allowed) -> warning on the TV, any time
  controller   a game controller is seen in hand -> starts the daily game countdown in the TV's game mode
               (GAME_LIMIT_MINUTES per day in total; when it is used up, a "game time is over" screen appears)
  desk rules   during a Pomodoro work block: too few children in the desk zone (ABSENT_ENABLED) or a head
               resting on the desk (SLEEP_ENABLED); both are off when the camera watches the living room

Each warning is also spoken through the camera's own speaker (go2rtc two-way audio): a chime and a Turkish
message from vision/sounds/ (built by make_sounds.sh, copied to ~/Library/Caches/ScreenCoach/sounds).

If the camera's own motion tracking swings it away (for example towards the TV, whose picture always "moves"),
the watcher notices that the view no longer matches the normal view and sends the camera's PTZ calibration action
over the local miio protocol, which brings the head back to its centre. This needs CAMERA_IP and CAMERA_TOKEN.

Frames are processed in memory only and nothing leaves this Mac: the TV only receives short commands. With
--debug, annotated frames are saved to vision/snapshots/ (git-ignored) to check the camera angle.
Settings come from vision/.env (see .env.example). The daily game time is kept in vision/state.json.
"""

import argparse
import base64
import io
import math
import os
import subprocess
import sys
import threading
import time
from urllib.parse import quote
from collections import deque
from pathlib import Path

import numpy as np
import requests
from PIL import Image, ImageFilter
from ultralytics import YOLO, YOLOWorld

import notify
from rules import (Alerts, Day, Usage, Notice, PowerOffPlan, biggest, center_in, game_status_stale, head_down, held, past,
                   pin_problem, read_json, screen_limit_reached, too_close, write_json)

HERE = Path(__file__).resolve().parent
PHONE = 67  # COCO class id


def load_env(path):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


load_env(HERE / ".env")
env = os.environ.get
TV_URL = env("TV_URL", "http://TV_IP:8899").rstrip("/")
# Same PIN as app/service/pin.txt on the TV (tools/set-pin.sh writes both).
# Too close to the screen (calibrated from the phone page, kept in near.json)
NEAR_ENABLED = env("NEAR", "1") == "1"
NEAR_RATIO = float(env("NEAR_RATIO", "0.85"))  # person at least this tall vs. the calibrated height
NEAR_SPOT = float(env("NEAR_SPOT", "0.2"))  # and within this distance of the calibrated spot (frame = 1)
NEAR_FRAMES = int(env("NEAR_FRAMES", "2"))  # consecutive frames before darkening / before clearing
POWER_OFF_DELAY = float(env("POWER_OFF_DELAY_SECONDS", "60"))
TV_HEADERS = {"X-ScreenCoach-Pin": env("SCREENCOACH_PIN", "")} if env("SCREENCOACH_PIN") else {}
FRAME_URL = env("FRAME_URL", "http://127.0.0.1:1984/api/frame.jpeg?src=calisma")
GO2RTC = env("GO2RTC_URL", "http://127.0.0.1:1984")
CAMERA = env("CAMERA_STREAM", "calisma")
SPEAKER = env("CAMERA_SPEAKER", "1") == "1"
# go2rtc passes the path to ffmpeg on a command line, so keep it free of spaces.
SOUNDS_DIR = Path(env("SOUNDS_DIR", str(Path.home() / "Library/Caches/ScreenCoach/sounds")))
INTERVAL = float(env("INTERVAL_SECONDS", "5"))
PERSON_CONF = float(env("PERSON_CONFIDENCE", "0.45"))
PHONE_CONF = float(env("PHONE_CONFIDENCE", "0.35"))
CONTROLLER_CONF = float(env("CONTROLLER_CONFIDENCE", "0.25"))
# Sofa phone rule
PHONE_MINUTES = float(env("PHONE_MINUTES", "15"))
PHONE_GAP_SECONDS = float(env("PHONE_GAP_SECONDS", "120"))  # phone out of sight this long ends the streak
PHONE_COOLDOWN_SECONDS = float(env("PHONE_COOLDOWN_SECONDS", "600"))
# Game controller rule
GAME_LIMIT_MINUTES = float(env("GAME_LIMIT_MINUTES", "60"))
CONTROLLER_HITS = int(env("CONTROLLER_HITS", "3"))  # frames out of the last 5
GAMEOVER_COOLDOWN_SECONDS = float(env("GAMEOVER_COOLDOWN_SECONDS", "1800"))
GAME_ANNOUNCE_MINUTES = float(env("GAME_ANNOUNCE_MINUTES", "30"))  # say the time left every N minutes of play
GAME_LAST_CALL_MINUTES = float(env("GAME_LAST_CALL_MINUTES", "5"))  # and once more when this much is left
VOICE = env("VOICE", "Yelda")
# Bring the camera back when its motion tracking turns it away (local miio protocol, needs the device token)
CAMERA_IP = env("CAMERA_IP", "")
CAMERA_TOKEN = env("CAMERA_TOKEN", "")
RECENTER = env("RECENTER", "1") == "1" and bool(CAMERA_IP and CAMERA_TOKEN)
AWAY_CORRELATION = float(env("AWAY_CORRELATION", "0.55"))  # below this the view counts as turned away
AWAY_SECONDS = float(env("AWAY_SECONDS", "45"))
RECENTER_SETTLE_SECONDS = float(env("RECENTER_SETTLE_SECONDS", "60"))  # calibration sweeps, then stops
RECENTER_COOLDOWN_SECONDS = float(env("RECENTER_COOLDOWN_SECONDS", "180"))
PHOTO_ON_TV = env("PHOTO_ON_TV", "1") == "1"  # show the camera snapshot on the TV with warnings and game start
PHOTO_SECONDS = float(env("PHOTO_SECONDS", "15"))
GAME_MESSAGE = "Oyun süresi"
# Telegram messages to the parent (notify.py); the daily summary goes out at this local time
SUMMARY_AT = env("SUMMARY_AT", "21:00")
# Screen time: which app is on the TV screen, asked once a minute over the TV's local REST API (ids found on this TV:
# YouTube, Netflix, Prime Video, Disney+, Spotify, Apple TV, HBO Max, Internet). Add more ids with TV_APPS_EXTRA.
TV_APPS = [a for a in (env("TV_APPS", "111299001912,3201907018807,3201910019365,3201901017640,3201606009684,"
                                     "3201807016597,3202301029760,3201907018784") + "," + env("TV_APPS_EXTRA", ""))
           .split(",") if a.strip()]
APP_POLL_SECONDS = float(env("APP_POLL_SECONDS", "60"))
SCREEN_LIMIT_MINUTES = float(env("SCREEN_LIMIT_MINUTES", "0"))  # TV on per day, all apps; 0 = no limit
SCREEN_LIMIT_REPEAT_SECONDS = float(env("SCREEN_LIMIT_REPEAT_SECONDS", "600"))  # show the card again if closed
NOW_REPORT_MINUTES = float(env("NOW_REPORT_MINUTES", "30"))  # "on the TV now" message every N minutes; 0 = off
# Desk rules (study)
ABSENT_ENABLED = env("ABSENT_ENABLED", "0") == "1"
SLEEP_ENABLED = env("SLEEP_ENABLED", "0") == "1"
EXPECTED = int(env("EXPECTED_CHILDREN", "1"))
DESK = tuple(float(v) for v in env("DESK_ZONE", "0,0,1,1").split(","))
ABSENT_SECONDS = float(env("ABSENT_SECONDS", "90"))
SLEEP_SECONDS = float(env("SLEEP_SECONDS", "180"))
COOLDOWN_SECONDS = float(env("COOLDOWN_SECONDS", "180"))


class Watcher:
    def __init__(self, debug=False):
        self.pose = YOLO(str(HERE / "yolo11n-pose.pt"))
        self.det = YOLO(str(HERE / "yolo11n.pt"))
        self.world = YOLOWorld(str(HERE / "yolov8s-worldv2.pt"))
        self.world.set_classes(["game controller", "gamepad"])
        self.debug = debug
        self.day = Day(HERE / "state.json", GAME_LIMIT_MINUTES)
        self.phone_since = self.phone_last = None
        self.controller = deque(maxlen=5)
        self.absent_since = self.down_since = None
        self.last_sent = {}
        self.last_tick = None
        self.last_image = None
        self.announced_end = False
        self.next_announce = None
        self.last_call_done = False
        self.alerts = Alerts(HERE / "alerts.json")
        self.bot = notify.from_env()
        self.bot_notice = Notice()
        self.usage = None  # set by run(): today's screen minutes (Screen)

    # ---- perception ----
    def analyse(self, image):
        self.last_image = image
        w, h = image.size
        pose = self.pose(image, conf=PERSON_CONF, verbose=False)[0]
        people = []
        if pose.boxes is not None and len(pose.boxes):
            kps = pose.keypoints.data.tolist() if pose.keypoints is not None else [None] * len(pose.boxes)
            people = list(zip(pose.boxes.xyxy.tolist(), kps))
        found = {"people": len(people), "phone": False, "controller": False, "desk": 0, "down": False,
                 "big": biggest(people, w, h)}
        if people:
            det = self.det(image, conf=PHONE_CONF, classes=[PHONE], verbose=False)[0]
            world = self.world(image, conf=CONTROLLER_CONF, verbose=False)[0]
            phones = det.boxes.xyxy.tolist() if det.boxes is not None else []
            pads = world.boxes.xyxy.tolist() if world.boxes is not None else []
            found["phone"] = any(held(p, people, w) for p in phones)
            found["controller"] = any(held(p, people, w) for p in pads)
            if self.debug:
                self.save_debug(pose, det, world)
        desk_people = [(b, k) for b, k in people if center_in(b, DESK, w, h)]
        found["desk"] = len(desk_people)
        found["down"] = any(k is not None and head_down(k) for _, k in desk_people)
        return found

    def save_debug(self, *results):
        out = HERE / "snapshots"
        out.mkdir(exist_ok=True)
        stamp = time.strftime("%H%M%S")
        for name, result in zip(("pose", "phone", "controller"), results):
            Image.fromarray(result.plot()[..., ::-1]).save(out / f"{stamp}-{name}.jpg")

    # ---- TV ----
    def post(self, path, body):
        """The TV's answer, or {} when the TV did not answer or refused the PIN (both are logged)."""
        r = tv_request("POST", path, body)
        if r is None:
            print(time.strftime("%H:%M:%S"), "TV did not answer:", path, flush=True)
        return r if r and r is not REFUSED else {}

    def show_photo(self, caption):
        """Sends a downscaled copy of the current frame to the TV (local network only, not stored)."""
        if not PHOTO_ON_TV or self.last_image is None:
            return
        img = self.last_image.copy()
        img.thumbnail((960, 540))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=75)
        self.post("/api/photo", {"image": base64.b64encode(buf.getvalue()).decode(), "seconds": PHOTO_SECONDS,
                                 "caption": caption})

    def warn(self, kind, text, now, cooldown, anytime=True):
        if now - self.last_sent.get(kind, 0) < cooldown:
            return
        self.show_photo("Seni görüyorum!")
        r = self.post("/api/nudge", {"kind": kind, "text": text, "anytime": anytime})
        if r.get("shown"):
            self.last_sent[kind] = now
            speak(kind)
            print(time.strftime("%H:%M:%S"), "warning:", kind, flush=True)

    def announce_game_time(self, tv):
        """Every GAME_ANNOUNCE_MINUTES of play, and once at GAME_LAST_CALL_MINUTES left, say the time left twice."""
        left = tv.get("left", 0) / 60000
        if self.next_announce is None:
            # First call in this countdown: schedule the next half-hour mark (and the last call).
            self.next_announce = left - GAME_ANNOUNCE_MINUTES
            self.last_call_done = left <= GAME_LAST_CALL_MINUTES
            return
        due = None
        if self.next_announce > GAME_LAST_CALL_MINUTES and left <= self.next_announce:
            due = round(left)
            self.next_announce -= GAME_ANNOUNCE_MINUTES
        elif not self.last_call_done and left <= GAME_LAST_CALL_MINUTES:
            due = max(1, round(left))
            self.last_call_done = True
        if due:
            say_text("gameLeft", f"Oyun süresinin bitmesine {due} dakika kaldı.")
            self.show_photo(f"Oyunun bitmesine {due} dk!")
            print(time.strftime("%H:%M:%S"), f"announced: {due} min left", flush=True)

    def report_game(self, tv):
        """Shows today's game time on the phone page. Runs every round, also when the camera gives no frames,
        and sends again whenever the TV shows something else (for example after its service restarted)."""
        self.day.roll()
        used = round(self.day.used)
        if game_status_stale(tv.get("game"), used, GAME_LIMIT_MINUTES):
            self.post("/api/game-status", {"used": used, "limit": GAME_LIMIT_MINUTES})

    def check_screen(self, tv, now):
        """Shows today's screen time on the phone page; when SCREEN_LIMIT_MINUTES is used up, shows a card on the
        TV (again every SCREEN_LIMIT_REPEAT_SECONDS if closed) and tells the parent once."""
        u = self.usage
        u.roll()
        if game_status_stale(tv.get("screen"), round(u.tv), SCREEN_LIMIT_MINUTES):
            self.post("/api/screen-status", {"used": round(u.tv), "limit": SCREEN_LIMIT_MINUTES})
        if SCREEN_LIMIT_MINUTES > 0 and u.tv >= SCREEN_LIMIT_MINUTES:
            self.tell("screen_limit", notify.message("screen_limit", used=u.tv), now)
        if screen_limit_reached(u.tv, SCREEN_LIMIT_MINUTES, tv) and \
                now - self.last_sent.get("screen_limit", 0) >= SCREEN_LIMIT_REPEAT_SECONDS:
            if self.post("/api/start", {"mode": "card", "minutes": 0, "stay": True, "label": "Ekran",
                                        "message": "Bugünlük ekran süresi bitti. Yarın görüşürüz!"}):
                self.last_sent["screen_limit"] = now
                print(time.strftime("%H:%M:%S"), "screen time over for today", flush=True)

    # ---- parent messages (Telegram) ----
    def tell(self, key, text, now):
        """Sends one message per event (see rules.Alerts); a failure is logged once and retried later."""
        if not self.bot.ready or not self.alerts.due(key, now):
            return
        ok = self.bot.send(text)
        self.alerts.record(key, ok, now)
        line = self.bot_notice.update(self.bot.problem)
        if line:
            print(time.strftime("%H:%M:%S"), line, flush=True)
        if ok:
            print(time.strftime("%H:%M:%S"), "telegram:", key, flush=True)

    def report_parent(self, tv, now):
        """Messages that follow the TV's state, so they go out also when the camera gives no frames."""
        if tv.get("finished") and tv.get("message") == GAME_MESSAGE:
            self.tell("game_over", notify.message("game_over", used=self.day.used), now)
        last_round = tv.get("lastRound") or {}
        if last_round.get("status") == "asked":
            self.tell(f"last_round:{last_round.get('at')}", notify.message("last_round"), now)

    def summary(self, now):
        """Today's totals once a day at SUMMARY_AT, also when the TV is off."""
        if past(time.localtime(now), SUMMARY_AT):
            self.day.roll()
            u = self.usage
            if u:
                u.roll()
            self.tell("summary", notify.message("summary", game=self.day.used, tv=u.tv if u else None,
                                                apps=u.top() if u else None), now)

    # ---- rules ----
    def step(self, f, tv, now):
        dt = 0 if self.last_tick is None else min(now - self.last_tick, 60)
        self.last_tick = now
        self.day.roll()

        # Game time: count minutes while our game countdown runs on the TV.
        game_running = bool(tv.get("end")) and tv.get("message") == GAME_MESSAGE and not tv.get("finished")
        if game_running:
            self.day.add(dt / 60)
        game_over_screen = tv.get("finished") and tv.get("message") == GAME_MESSAGE
        if game_over_screen and self.day.remaining() > 0:
            self.day.add(self.day.remaining())  # the TV says time is up
        if game_over_screen and not self.announced_end:
            speak("gameOver")
        self.announced_end = bool(game_over_screen)
        if game_running:
            self.announce_game_time(tv)
        else:
            self.next_announce = None

        # Controller in hand: start the game countdown, or show that today's game time is over.
        self.controller.append(f["controller"])
        idle_tv = not tv.get("end") and not tv.get("pomo") and not tv.get("finished")
        screen_over = SCREEN_LIMIT_MINUTES > 0 and self.usage is not None and self.usage.tv >= SCREEN_LIMIT_MINUTES
        if sum(self.controller) >= CONTROLLER_HITS and idle_tv and not screen_over:
            left = self.day.remaining()
            if left >= 1:
                r = self.post("/api/start", {"mode": "corner", "source": "hdmi", "minutes": math.ceil(left),
                                             "message": GAME_MESSAGE,
                                             "finalText": "Oyun süresi bitti! Kolu bırakma zamanı."})
                if r.get("end"):  # only announce what the TV really started
                    speak("gameStart")
                    self.show_photo("Oyun başladı!")
                    print(time.strftime("%H:%M:%S"), f"game countdown started: {math.ceil(left)} min", flush=True)
                else:
                    print(time.strftime("%H:%M:%S"), "game countdown NOT started: the TV did not accept it",
                          flush=True)
                self.controller.clear()  # try again after the next CONTROLLER_HITS frames
            elif now - self.last_sent.get("gameover", 0) >= GAMEOVER_COOLDOWN_SECONDS:
                r = self.post("/api/start", {"mode": "card", "minutes": 0, "stay": True, "label": "Oyun",
                                             "message": "Bugünlük oyun süresi bitti. Yarın görüşürüz!"})
                if r:
                    self.last_sent["gameover"] = now
                    speak("gameOver")
                    print(time.strftime("%H:%M:%S"), "game time over for today", flush=True)

        # Phone in hand for PHONE_MINUTES (gaps up to PHONE_GAP_SECONDS are ignored).
        if f["phone"]:
            self.phone_since = self.phone_since or now
            self.phone_last = now
        elif self.phone_last and now - self.phone_last > PHONE_GAP_SECONDS:
            self.phone_since = self.phone_last = None
        if self.phone_since and now - self.phone_since >= PHONE_MINUTES * 60:
            self.warn("phone", f"{int(PHONE_MINUTES)} dakikadır telefondasın. Hadi biraz ara ver!", now,
                      PHONE_COOLDOWN_SECONDS)
            self.tell(f"phone:{int(self.phone_since)}", notify.message("phone", minutes=PHONE_MINUTES), now)

        # Desk rules during a study block.
        if tv.get("phase") == "work":
            if ABSENT_ENABLED:
                self.absent_since = (self.absent_since or now) if f["desk"] < EXPECTED else None
                if self.absent_since and now - self.absent_since >= ABSENT_SECONDS:
                    self.warn("absent", "", now, COOLDOWN_SECONDS, anytime=False)
            if SLEEP_ENABLED:
                self.down_since = (self.down_since or now) if f["down"] else None
                if self.down_since and now - self.down_since >= SLEEP_SECONDS:
                    self.warn("sleep", "", now, COOLDOWN_SECONDS, anytime=False)
        else:
            self.absent_since = self.down_since = None


def speak(kind):
    """Plays vision/sounds/<kind>.wav on the camera speaker. Runs in the background so checks continue."""
    sound = SOUNDS_DIR / f"{kind}.wav"
    if not SPEAKER or not sound.exists():
        return

    def worker():
        # The camera accepts audio only while its stream is open, so hold a viewer open during playback.
        hold = threading.Event()

        def viewer():
            try:
                with requests.get(f"{GO2RTC}/api/stream.mp4?src={CAMERA}", stream=True, timeout=10) as r:
                    for _ in r.iter_content(65536):
                        if hold.is_set():
                            break
            except requests.RequestException:
                pass

        t = threading.Thread(target=viewer, daemon=True)
        t.start()
        time.sleep(4)
        src = quote(f"ffmpeg:{sound}#audio=opus#input=file", safe="")
        try:
            requests.post(f"{GO2RTC}/api/streams?dst={CAMERA}&src={src}", timeout=15)
        except requests.RequestException as e:
            print("speaker error:", e, flush=True)
        time.sleep(10)
        hold.set()

    threading.Thread(target=worker, daemon=True).start()


def say_text(name, text, times=2):
    """Speaks a Turkish sentence (repeated `times` times) on the camera speaker, made with macOS's offline voice."""
    if not SPEAKER:
        return
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    out = SOUNDS_DIR / f"{name}.wav"
    tmp = SOUNDS_DIR / f"{name}.aiff"
    spoken = " [[slnc 900]] ".join([text] * times)  # pause between repeats
    try:
        subprocess.run(["say", "-v", VOICE, "-o", str(tmp), spoken], check=True, timeout=30)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(tmp), "-ac", "1", "-ar", "48000", str(out)],
                       check=True, timeout=30)
        tmp.unlink(missing_ok=True)
    except (OSError, subprocess.SubprocessError) as e:
        print("voice error:", e, flush=True)
        return
    speak(name)


class Aim:
    """Keeps the camera pointed at its normal view.

    The reference is a 64x36 grey thumbnail held in memory only. Views are compared with a correlation that ignores
    overall brightness, so lights going on or off do not count as the camera turning.
    """

    SIIID, CALIBRATE_AIID = 2, 1  # xiaomi.camera.c01a01: camera-control / ptz-calibrate

    def __init__(self):
        self.reference = None
        self.away_since = None
        self.busy_until = 0.0
        self.last_move = 0.0
        self.device = None
        if RECENTER:
            from miio import MiotDevice  # imported only when the feature is configured
            self.device = MiotDevice(CAMERA_IP, CAMERA_TOKEN, timeout=5)

    @staticmethod
    def thumb(image):
        g = np.asarray(image.convert("L").resize((64, 36)).filter(ImageFilter.GaussianBlur(1)), dtype=np.float32)
        g -= g.mean()
        return g / (g.std() + 1e-6)

    def similarity(self, image):
        return float((self.thumb(image) * self.reference).mean()) if self.reference is not None else 1.0

    def settling(self, now):
        return now < self.busy_until

    def recenter(self, now, why):
        try:
            self.device.call_action_by(self.SIIID, self.CALIBRATE_AIID)
            print(time.strftime("%H:%M:%S"), "camera recentred:", why, flush=True)
        except Exception as e:  # miio raises its own exception types
            print("camera control error:", e, flush=True)
        self.last_move = now
        self.busy_until = now + RECENTER_SETTLE_SECONDS
        self.reference = None  # take a fresh reference once the head has stopped
        self.away_since = None

    def check(self, image, now):
        """Returns True while frames should not be used (camera moving back)."""
        if not self.device:
            return False
        if self.settling(now):
            return True
        if self.reference is None:
            self.reference = self.thumb(image)
            return False
        if self.similarity(image) < AWAY_CORRELATION:
            self.away_since = self.away_since or now
            if now - self.away_since >= AWAY_SECONDS and now - self.last_move >= RECENTER_COOLDOWN_SECONDS:
                self.recenter(now, "view turned away")
                return True
        else:
            self.away_since = None
        return False


REFUSED = {"error": "pin"}  # answer of tv_request() when the TV refused our PIN (compare with `is`)
PIN_NOTICE = Notice()


def tv_request(method, path, body=None):
    """One request to the ScreenCoach service on the TV.

    Returns its JSON answer, None when the TV does not answer (normal while it is off), or REFUSED when it refused
    the PIN. A refused PIN is logged once when it starts and once when it is fixed, not every few seconds.
    """
    try:
        r = requests.request(method, TV_URL + path, json=body, headers=TV_HEADERS, timeout=5)
    except requests.RequestException:
        return None
    problem = pin_problem(r.status_code)
    line = PIN_NOTICE.update(problem)
    if line:
        print(time.strftime("%H:%M:%S"), line, flush=True)
    if problem:
        return REFUSED
    try:
        return r.json() if r.ok else None
    except ValueError:
        return None


def tv_state():
    return tv_request("GET", "/api/state")


class Near:
    """Darkens the TV while a child stands too close to it.

    The phone page asks for a calibration while the child stands at the "too close" spot; the tallest
    person in that frame becomes the reference. Later, someone at least NEAR_RATIO as tall within
    NEAR_SPOT of that spot counts as too close. Nothing but these three numbers is stored.
    """

    def __init__(self, path):
        self.path = path
        self.ref = read_json(path)
        self.cal_id = None
        self.hits = self.misses = 0
        self.active = False

    def close(self, big):
        return too_close(self.ref, big, NEAR_RATIO, NEAR_SPOT)

    def step(self, found, tv, post):
        cal = tv.get("nearCalibrate") or {}
        if cal.get("id") and cal["id"] != self.cal_id and not cal.get("result"):
            self.cal_id = cal["id"]
            big = found.get("big")
            if big:
                self.ref = {"x": round(big[0], 3), "y": round(big[1], 3), "h": round(big[2], 3)}
                write_json(self.path, self.ref)
                post("/api/near-calibrated", {"ok": True, "text": "Yakınlık ayarı kaydedildi ✓"})
                print(time.strftime("%H:%M:%S"), "near calibrated:", self.ref, flush=True)
            else:
                post("/api/near-calibrated", {"ok": False, "text": "Kamerada kimse görünmedi, tekrar deneyin."})
        if not NEAR_ENABLED:
            return False
        if self.close(found.get("big")):
            self.hits, self.misses = self.hits + 1, 0
        else:
            self.hits, self.misses = 0, self.misses + 1
        if not self.active and self.hits >= NEAR_FRAMES:
            self.active = True
            speak("close")
            print(time.strftime("%H:%M:%S"), "too close to the screen", flush=True)
        elif self.active and self.misses >= NEAR_FRAMES:
            self.active = False
            post("/api/near", {"on": False})
        if self.active:
            post("/api/near", {"on": True})  # refreshed every frame; the TV clears it on its own if we stop
        return self.active


class PowerOff:
    """Turns the TV off once per finished countdown when the phone asked for it (see tv_power.py).

    The handled countdown is kept in power.json (PowerOffPlan), so a watcher restart does not turn the TV off again.
    """

    def __init__(self, path):
        self.plan = PowerOffPlan(path, POWER_OFF_DELAY)
        self.host = TV_URL.split("//")[-1].split(":")[0].split("/")[0]

    def check(self, tv, now):
        if not self.plan.due(tv, now):
            return
        try:
            import tv_power
            ok = tv_power.turn_off(self.host)
        except Exception as e:  # missing token or library: keep watching
            ok = False
            print("TV power-off error:", e, flush=True)
        tries = self.plan.record(tv, ok, now)
        result = "done" if ok else f"not done (attempt {tries} of {PowerOffPlan.TRIES})"
        print(time.strftime("%H:%M:%S"), "TV power-off:", result, flush=True)


UI_APP = "ScrnCoach1.Screen"


class Revive:
    """After the TV comes back from standby its ScreenCoach service may not be running, so the phone page
    does not open. When the TV is on but the service does not answer, start the app (that starts the
    service), then tell the service to close the screen again."""

    def __init__(self):
        self.host = TV_URL.split("//")[-1].split(":")[0].split("/")[0]
        self.misses = 0
        self.last_try = 0

    def check(self, now):
        import tv_power
        if tv_power.power_state(self.host) != "on":
            self.misses = 0
            return
        self.misses += 1
        if self.misses < 2 or now - self.last_try < 120:
            return
        self.last_try = now
        try:
            requests.post(f"http://{self.host}:8001/api/v2/applications/{UI_APP}", timeout=5)
        except requests.RequestException as e:
            print("app launch error:", e, flush=True)
            return
        for _ in range(15):
            time.sleep(2)
            if tv_state() is not None:
                tv_request("POST", "/api/hide-ui", {})  # never raises; a failure only leaves the screen open
                print(time.strftime("%H:%M:%S"), "ScreenCoach service restarted", flush=True)
                self.misses = 0
                return
        print(time.strftime("%H:%M:%S"), "ScreenCoach service did not start", flush=True)


class Screen:
    """Counts the minutes the TV is on and which app is on screen, and now and then tells the parent what is on.
    Only the app's name is used; the picture on the TV is never read."""

    def __init__(self, path):
        self.host = TV_URL.split("//")[-1].split(":")[0]
        self.usage = Usage(path)
        self.last = None
        self.app = None

    def visible_app(self):
        for app_id in TV_APPS:
            try:
                r = requests.get(f"http://{self.host}:8001/api/v2/applications/{app_id.strip()}", timeout=3)
                if r.ok and r.json().get("visible"):
                    return r.json().get("name") or app_id
            except (requests.RequestException, ValueError):
                return self.app  # TV busy or going to standby: keep the last answer
        return None

    def on(self, now, w):
        if self.last is not None and now - self.last < APP_POLL_SECONDS:
            return
        minutes = 0 if self.last is None else min(now - self.last, 2 * APP_POLL_SECONDS) / 60
        self.last = now
        self.app = self.visible_app()
        self.usage.add(self.app, minutes)
        if NOW_REPORT_MINUTES > 0 and self.usage.tv >= 1:
            slot = int(now // (NOW_REPORT_MINUTES * 60))
            used = self.usage.apps.get(self.app, 0) if self.app else self.usage.tv
            w.tell(f"now:{slot}", notify.message("now", app=self.app, minutes=used), now)

    def off(self):
        self.last = None  # the time the TV is off is not counted


def grab(tries=3):
    """One camera frame. go2rtc sometimes answers with a broken image while the camera link resets: retry."""
    for attempt in range(tries):
        r = requests.get(FRAME_URL, timeout=20)
        r.raise_for_status()
        try:
            return Image.open(io.BytesIO(r.content)).convert("RGB")
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(0.7)


def run(args):
    w = Watcher(debug=args.debug)
    aim = Aim()
    power = PowerOff(HERE / "power.json")
    near = Near(HERE / "near.json")
    revive = Revive()
    camera = Notice()
    screen = Screen(HERE / "usage.json")
    w.usage = screen.usage
    if aim.device:
        aim.recenter(time.time(), "start")  # begin from the centre so the reference is the normal view
    if args.image:
        print(w.analyse(Image.open(args.image).convert("RGB")))
        return
    print(f"watching: TV {TV_URL}, phone {PHONE_MINUTES:g} min, game {GAME_LIMIT_MINUTES:g} min/day", flush=True)
    while True:
        w.summary(time.time())
        tv = tv_state()
        if tv is REFUSED:
            time.sleep(60)  # wrong PIN (logged once): the service runs, so do not restart it or read the camera
            continue
        if tv is None:
            screen.off()
            revive.check(time.time())  # TV on but ScreenCoach not answering: start it
            time.sleep(15)  # TV off or unreachable: the camera is not read
            continue
        revive.misses = 0
        power.check(tv, time.time())
        w.report_game(tv)
        w.report_parent(tv, time.time())
        screen.on(time.time(), w)
        w.check_screen(tv, time.time())
        try:
            frame = grab()
            camera_line = camera.update(None)
            if camera_line:
                print(time.strftime("%H:%M:%S"), camera_line, flush=True)
            if aim.check(frame, time.time()):
                time.sleep(INTERVAL)  # the camera is turning back; skip this frame
                continue
            found = w.analyse(frame)
        except (requests.RequestException, OSError) as e:
            # Logged when frames stop and when they come back, not every few seconds.
            camera_line = camera.update(f"no camera frames ({type(e).__name__}): rules are paused")
            if camera_line:
                print(time.strftime("%H:%M:%S"), camera_line, "|", e, flush=True)
            time.sleep(INTERVAL)
            continue
        w.step(found, tv, time.time())
        too_close = near.step(found, tv, w.post)
        if too_close or (found.get("big") and found["big"][2] >= 0.4):
            aim.away_since = None  # someone close to the camera hides the view; that is not the camera turning
        if args.verbose:
            print(time.strftime("%H:%M:%S"), found, f"game {w.day.used:.1f}/{GAME_LIMIT_MINUTES:g}", flush=True)
        # Check faster while someone is near the screen or a calibration is waiting.
        busy = too_close or near.hits or (tv.get("nearCalibrate") or {}).get("result") is None and tv.get("nearCalibrate")
        time.sleep(1 if busy else INTERVAL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", help="analyse one image file and exit")
    parser.add_argument("--debug", action="store_true", help="save annotated frames to vision/snapshots/")
    parser.add_argument("--verbose", action="store_true", help="print every check")
    try:
        run(parser.parse_args())
    except KeyboardInterrupt:
        sys.exit(0)
