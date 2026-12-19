"use strict";
// ScreenCoach background service (Tizen web service, ES5 for the Node v4.4.3 runtime of Tizen 5.5).
// - Serves the phone control page on port 8899.
// - Keeps the countdown. Two display modes:
//     corner: the message app shows the current input (PlayStation/HDMI) full screen with a small
//             countdown in the top-right corner; it comes back if someone closes it.
//     card:   full-screen reminder cards that close after a few seconds.
//     pomodoro: full-screen study timer (work / short break / long break rounds).
// - When time is up, shows a final "good night" screen that stays until it is cancelled or extended
//   from the phone. (Tizen 5.5 does not let an app on the TV press the TV's own power key.)
var http = require("http");
var fs = require("fs");
var os = require("os");

var PORT = 8899;
var UI_APP_ID = "ScrnCoach1.Screen";
var CARD_SECONDS_DEFAULT = 15;
var REMINDER_MINUTES = [30, 15, 10, 5, 2, 1]; // card mode: reminders at these minutes left
var STICKY_HIDDEN_MS = 10000; // corner mode: reopen the counter after it has been gone this long
var FINAL_HIDDEN_MS = 3000; // time-is-up screen: reopen it almost at once (long Back / Home close any app)
var STICKY_CHECK_MS = 3000;
var MAX_BODY = 8192;
var MAX_PHOTO_BODY = 600000; // one downscaled JPEG from the camera watcher, base64
var NEAR_HOLD_MS = 15000; // "too close" stays on this long after the watcher's last report
var LAST_ROUND_MINUTES = 10; // "finish this match": one extra round per day, approved from the phone
var LAST_ROUND_WAIT_MS = 2 * 60 * 1000; // an unanswered request expires after this
var PIN_MAX_FAILS = 5; // wrong PINs from one address before it is locked out
var PIN_LOCK_MS = 5 * 60 * 1000;

var server = null;
var photoData = null; // Buffer, kept only while the photo is on screen
var photoSeq = 0;
var tickTimer = null;
var stickyTimer = null;

var state = {
  seq: 0,
  message: "",
  mode: "corner", // "corner" | "card" | "pomodoro"
  label: "", // small heading on full-screen cards (default "Uyku vakti")
  finalText: "", // text of the time-is-up screen (default good-night text)
  nextStep: "", // the same "what comes next" line on every time-is-up screen, e.g. "Dişler → kitap → uyku"
  game: null, // daily game time reported by the camera watcher: { used, limit } in minutes
  screen: null, // today's TV-on time (all apps) from the camera watcher: { used, limit } in minutes, limit 0 = none
  photo: null, // camera snapshot shown on the TV: { id, caption, until } (the JPEG itself is in photoData)
  wifi: 0, // guest Wi-Fi QR code on the TV until this time (ms), 0 = off; independent of countdowns
  nudge: null, // study warning from the camera watcher: { id, kind, text, until }
  pomo: null, // pomodoro plan: { segments: [{ kind, ms }], start, pausedAt, pausedTotal, done }
  near: null, // child too close to the screen, reported by the camera watcher: { since, until }
  nearCalibrate: null, // calibration request from the phone: { id, result: null | { ok, text } }
  hideUi: 0, // set by the watcher after it started the app only to wake this service: the screen closes itself
  style: "big", // warnings: "big" (5 min / 1 min colours, red last 10 s, reminder cards) | "small" (calm, no countdown)
  source: "hdmi", // corner mode: "hdmi" (game console) | "tv" (broadcast)
  end: 0, // countdown end (ms), 0 = no countdown
  cardSeconds: CARD_SECONDS_DEFAULT,
  pending: [],
  finalShown: false,
  finishedAt: 0, // when the time-is-up screen appeared (ms)
  lastRound: null, // { status: "asked" | "approved" | "denied", at: ms } for the current time-is-up screen
  lastRoundDay: "", // local date (YYYY-MM-DD) on which the extra round was used
  powerOff: false, // the camera watcher on the Mac turns the TV off a minute after time is up
  hiddenSince: 0,
  card: null // { id, kind: "start"|"reminder"|"final"|"message"|"corner", until: ms or 0 }
};

function now() { return Date.now(); }

// ---- PIN ----
// The phone page and the camera watcher must send the PIN in the X-ScreenCoach-Pin header.
// The PIN lives in service/pin.txt (git-ignored, written by tools/set-pin.sh). The TV's own screen
// talks to the service over loopback and needs no PIN. Without pin.txt the API stays open.
var PIN = "";
try { PIN = String(fs.readFileSync(__dirname + "/pin.txt", "utf8")).replace(/\s+/g, ""); } catch (e) { PIN = ""; }
var pinFails = {}; // address -> { count, until }

function clientAddress(req) { return String((req.socket && req.socket.remoteAddress) || ""); }
function isLoopback(req) { return /(^|:)127\.0\.0\.1$|^::1$/.test(clientAddress(req)); }

function sameText(a, b) {
  if (a.length !== b.length) { return false; }
  var diff = 0;
  for (var i = 0; i < a.length; i++) { diff |= a.charCodeAt(i) ^ b.charCodeAt(i); }
  return diff === 0;
}

// Returns "ok", "pin" (missing or wrong) or "locked" (too many wrong PINs from this address).
function checkPin(req) {
  if (!PIN || isLoopback(req)) { return "ok"; }
  var addr = clientAddress(req);
  var f = pinFails[addr];
  if (f && f.until > now()) { return "locked"; }
  var given = String(req.headers["x-screencoach-pin"] || "");
  if (!given) { return "pin"; }
  if (sameText(given, PIN)) { delete pinFails[addr]; return "ok"; }
  if (!f || f.until) { f = { count: 0, until: 0 }; }
  f.count += 1;
  if (f.count >= PIN_MAX_FAILS) { f.until = now() + PIN_LOCK_MS; }
  pinFails[addr] = f;
  return f.until ? "locked" : "pin";
}

// The TV's own LAN address, shown on the TV so the phone page can be found without hard-coding it.
function lanAddress() {
  var nets = os.networkInterfaces();
  for (var name in nets) {
    var list = nets[name] || [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].family === "IPv4" && !list[i].internal) { return list[i].address; }
    }
  }
  return "";
}

// ---- TV helpers ----
function tvApi(path, done) {
  var finished = false;
  var once = function (err, value) { if (!finished) { finished = true; done(err, value); } };
  var req = http.get({ host: "127.0.0.1", port: 8001, path: path }, function (res) {
    var data = "";
    res.on("data", function (c) { data += c; });
    res.on("end", function () {
      try { once(null, JSON.parse(data)); } catch (e) { once(e); }
    });
  });
  req.on("error", function (e) { once(e); });
  req.setTimeout(2000, function () { req.abort(); once(new Error("timeout")); });
}

// Guest Wi-Fi QR code (app/wifi.png, git-ignored: the code holds the Wi-Fi password).
var WIFI_MS = 10 * 60000; // closes itself so a forgotten QR code does not stay on the screen
var WIFI_READY = fs.existsSync(__dirname + "/../wifi.png");

function wifi(on) {
  state.wifi = on && WIFI_READY ? now() + WIFI_MS : 0;
  if (state.wifi) { launchUi(); }
}

function launchUi() {
  try { tizen.application.launch(UI_APP_ID, null, function () {}); } catch (e) { /* retried by sticky check */ }
}

// ---- countdown ----
function showCard(kind, seconds) {
  state.seq += 1;
  state.card = { id: state.seq, kind: kind, until: seconds > 0 ? now() + seconds * 1000 : 0 };
  state.hiddenSince = 0;
  launchUi();
}

function reset() {
  state.pomo = null;
  state.nudge = null;
  state.end = 0;
  state.pending = [];
  state.finalShown = false;
  state.finishedAt = 0;
  state.lastRound = null;
  state.powerOff = false;
  state.seq += 1;
  state.card = null;
}

function tick() {
  if (state.photo && state.photo.until <= now()) {
    state.photo = null;
    photoData = null; // the picture is not kept after it has been shown
  }
  if (state.pomo && !state.pomo.done && pomoElapsed(state.pomo) >= pomoTotal(state.pomo)) {
    state.pomo.done = true; // the done screen stays until stopped from the phone
  }
  if (!state.end) { return; }
  var left = state.end - now();
  if (left <= 0) {
    if (!state.finalShown) {
      state.finalShown = true;
      state.finishedAt = now();
      state.lastRound = null; // a new time-is-up screen starts without a request
      showCard("final", 0); // stays until cancelled or extended from the phone
    }
    return;
  }
  if (state.mode === "card") {
    var leftMin = left / 60000;
    while (state.pending.length && leftMin <= state.pending[0]) {
      var threshold = state.pending.shift();
      if (leftMin > threshold - 0.25) { showCard("reminder", state.cardSeconds); }
    }
  }
}

// How long the current screen may stay closed before the service opens it again (0 = do not bring it back).
// The corner counter, the study screen and the time-is-up screen come back; the time-is-up screen ends only
// from the phone (Cancel / +5 min), so a child cannot leave it with a long Back or Home press on the remote.
function stickyDelay() {
  var kind = state.card && state.card.kind;
  if (kind === "final" && state.finalShown) { return FINAL_HIDDEN_MS; }
  if (kind === "corner" && state.end && !state.finalShown) { return STICKY_HIDDEN_MS; }
  if (kind === "pomodoro" && state.pomo && !state.pomo.done) { return STICKY_HIDDEN_MS; }
  return 0;
}

// If the screen is closed (Back, Home, another app), bring it back.
function stickyCheck() {
  var delay = stickyDelay();
  if (!delay) {
    state.hiddenSince = 0;
    return;
  }
  tvApi("/api/v2/applications/" + UI_APP_ID, function (err, app) {
    if (err || !app) { return; }
    if (app.visible) {
      state.hiddenSince = 0;
    } else if (!state.hiddenSince) {
      state.hiddenSince = now();
    } else if (now() - state.hiddenSince >= delay) {
      state.hiddenSince = 0;
      launchUi();
    }
  });
}

// ---- pomodoro ----
function clampMin(value, fallback, max) {
  var n = Number(value);
  return Math.max(1, Math.min(max, isNaN(n) || n <= 0 ? fallback : Math.round(n)));
}

// Work, short break, work, ... with a long break after every 4th work block; ends after the last work block.
function pomodoroPlan(body) {
  var work = clampMin(body.work, 25, 120) * 60000;
  var shortBreak = clampMin(body.shortBreak, 5, 60) * 60000;
  var longBreak = clampMin(body.longBreak, 15, 60) * 60000;
  var rounds = clampMin(body.rounds, 4, 12);
  var segments = [];
  for (var i = 1; i <= rounds; i++) {
    segments.push({ kind: "work", ms: work, round: i });
    if (i < rounds) {
      segments.push(i % 4 === 0 ? { kind: "long", ms: longBreak, round: i } : { kind: "short", ms: shortBreak, round: i });
    }
  }
  return { segments: segments, rounds: rounds, start: now(), pausedAt: 0, pausedTotal: 0, done: false };
}

function pomoElapsed(p) {
  return (p.pausedAt || now()) - p.start - p.pausedTotal;
}

function pomoTotal(p) {
  return p.segments.reduce(function (sum, seg) { return sum + seg.ms; }, 0);
}

var NUDGE_SECONDS = 20;
var NUDGE_TEXT = {
  absent: "Masaya dön, ders zamanı!",
  phone: "Telefonu bırak, derse odaklan!",
  sleep: "Uyuma! Kalk, biraz esne ve devam et."
};
var nudgeSeq = 0;

// Current pomodoro segment ("work", "short", "long") or "" when no study session is running.
function pomoPhase() {
  var p = state.pomo;
  if (!p || p.done || p.pausedAt) { return ""; }
  var elapsed = pomoElapsed(p);
  for (var i = 0, acc = 0; i < p.segments.length; i++) {
    acc += p.segments[i].ms;
    if (elapsed < acc) { return p.segments[i].kind; }
  }
  return "";
}

// Study warnings are shown only during a study block. Warnings sent with "anytime" (sofa/phone rules) are
// shown as a banner over the study screen or the corner counter, otherwise as a short full-screen card.
function nudge(body) {
  var phase = pomoPhase();
  var anytime = body.anytime === true || body.anytime === "true";
  if (phase !== "work" && !anytime) { return false; }
  var kind = NUDGE_TEXT[body.kind] ? body.kind : "absent";
  var text = String(body.text || NUDGE_TEXT[kind]).slice(0, 120);
  nudgeSeq += 1;
  state.nudge = { id: nudgeSeq, kind: kind, text: text, until: now() + NUDGE_SECONDS * 1000 };
  var overlay = (state.pomo && !state.pomo.done) || (state.card && state.card.kind === "corner");
  if (overlay) {
    launchUi(); // bring the screen back if it was closed
  } else if (!state.card || state.card.kind !== "final") {
    state.label = "Uyarı";
    state.message = text;
    showCard("message", NUDGE_SECONDS);
  }
  return true;
}

function startPomodoro(body) {
  state.mode = "pomodoro";
  state.message = String(body.message || "").slice(0, 200);
  state.pomo = pomodoroPlan(body);
  showCard("pomodoro", 0);
}

function pause(on) {
  var p = state.pomo;
  if (!p || p.done) { return; }
  if (on && !p.pausedAt) {
    p.pausedAt = now();
  } else if (!on && p.pausedAt) {
    p.pausedTotal += now() - p.pausedAt;
    p.pausedAt = 0;
  }
}

function start(body) {
  var minutes = Math.max(0, Math.min(240, Number(body.minutes) || 0));
  reset();
  state.label = String(body.label || "").slice(0, 40);
  state.finalText = String(body.finalText || "").slice(0, 120);
  if (typeof body.nextStep === "string") { state.nextStep = body.nextStep.slice(0, 80); }
  if (body.mode === "pomodoro") { return startPomodoro(body); }
  state.message = String(body.message || "").slice(0, 200);
  state.mode = body.mode === "card" ? "card" : "corner";
  state.source = body.source === "tv" ? "tv" : "hdmi";
  state.style = body.style === "small" ? "small" : "big";
  state.powerOff = (body.powerOff === true || body.powerOff === "true") && minutes > 0;
  state.cardSeconds = Math.max(5, Math.min(120, Number(body.cardSeconds) || CARD_SECONDS_DEFAULT));
  if (minutes > 0) {
    state.end = now() + minutes * 60000;
    if (state.mode === "corner") {
      showCard("corner", 0);
    } else {
      state.pending = state.style === "small" ? [] : REMINDER_MINUTES.filter(function (m) { return m < minutes; });
      showCard("start", state.cardSeconds);
    }
  } else {
    var stay = body.stay === true || body.stay === "true";
    showCard("message", stay ? 0 : state.cardSeconds);
  }
}

function extend(minutes) {
  if (!state.end && !state.finalShown) { return; }
  var add = Math.max(1, Math.min(60, Number(minutes) || 5)) * 60000;
  var wasFinal = state.finalShown;
  state.end = (wasFinal ? now() : state.end) + add;
  state.finalShown = false;
  if (state.mode === "corner") {
    if (wasFinal || !state.card) { showCard("corner", 0); }
  } else {
    var leftMin = (state.end - now()) / 60000;
    state.pending = state.style === "small" ? [] : REMINDER_MINUTES.filter(function (m) { return m < leftMin; });
    if (wasFinal) { state.card = null; }
  }
}

function today() {
  var d = new Date();
  return d.getFullYear() + "-" + (d.getMonth() + 1) + "-" + d.getDate();
}
function lastRoundAvailable() {
  return state.finalShown && state.mode !== "pomodoro" && state.lastRoundDay !== today() &&
    (!state.lastRound || (state.lastRound.status === "asked" && now() - state.lastRound.at > LAST_ROUND_WAIT_MS));
}
// action: "ask" (TV remote OK on the time-is-up screen), "approve" or "deny" (phone).
function lastRound(action) {
  var r = state.lastRound;
  if (action === "ask") {
    if (!lastRoundAvailable()) { return false; }
    state.lastRound = { status: "asked", at: now() };
    return true;
  }
  if (!r || r.status !== "asked" || !state.finalShown) { return false; }
  if (action === "approve") {
    state.lastRoundDay = today();
    extend(LAST_ROUND_MINUTES);
    state.lastRound = { status: "approved", at: now() };
    return true;
  }
  state.lastRound = { status: "denied", at: now() };
  return true;
}
// Too close to the screen: the TV darkens while the watcher keeps reporting it.
function near(on) {
  if (!on) { state.near = null; return; }
  var fresh = !state.near || state.near.until < now();
  state.near = { since: fresh ? now() : state.near.since, until: now() + NEAR_HOLD_MS };
  if (fresh) { launchUi(); }
}
var nearCalibrateSeq = 0;
function dismiss(id) {
  if (!state.card || (id && state.card.id !== id)) { return; }
  // The final screen and the corner counter cannot be dismissed from the remote.
  if (state.card.kind === "final" || state.card.kind === "corner" || state.card.kind === "pomodoro") { return; }
  state.card = null;
}

function snapshot() {
  return {
    seq: state.seq,
    message: state.message,
    mode: state.mode,
    source: state.source,
    end: state.end,
    left: state.end ? Math.max(0, state.end - now()) : 0,
    finished: state.finalShown,
    finishedAt: state.finishedAt,
    lastRound: state.lastRound,
    lastRoundAvailable: lastRoundAvailable(),
    lastRoundMinutes: LAST_ROUND_MINUTES,
    powerOff: state.powerOff,
    style: state.style,
    nextStep: state.nextStep,
    near: !!(state.near && state.near.until > now()),
    nearCalibrate: state.nearCalibrate,
    hideUi: state.hideUi,
    phase: pomoPhase(),
    label: state.label,
    finalText: state.finalText,
    game: state.game,
    screen: state.screen,
    wifi: state.wifi > now(),
    wifiReady: WIFI_READY,
    photo: state.photo && state.photo.until > now() ? state.photo : null,
    nudge: state.nudge && state.nudge.until > now() ? state.nudge : null,
    pomo: state.pomo ? {
      segments: state.pomo.segments,
      rounds: state.pomo.rounds,
      elapsed: pomoElapsed(state.pomo),
      paused: !!state.pomo.pausedAt,
      done: state.pomo.done
    } : null,
    card: state.card,
    address: lanAddress(),
    serverNow: now()
  };
}

// ---- HTTP ----
function send(res, code, type, text) {
  res.writeHead(code, {
    "Content-Type": type,
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Content-Type, X-ScreenCoach-Pin",
    "Cache-Control": "no-store"
  });
  res.end(text);
}

function json(res, code, value) { send(res, code, "application/json; charset=utf-8", JSON.stringify(value)); }

function readBody(req, done, limit) {
  var data = "";
  var tooBig = false;
  var max = limit || MAX_BODY;
  req.on("data", function (chunk) {
    data += chunk;
    if (data.length > max) { tooBig = true; req.destroy(); }
  });
  req.on("end", function () {
    if (tooBig) { return done(null); }
    try { done(data ? JSON.parse(data) : {}); } catch (e) { done(null); }
  });
}

var PAGE = "<p>ScreenCoach</p>";
try {
  PAGE = fs.readFileSync(__dirname + "/page.html", "utf8");
} catch (e) { /* keep the fallback page */ }

function handle(req, res) {
  var path = (req.url || "/").split("?")[0];
  if (req.method === "OPTIONS") { return send(res, 204, "text/plain", ""); }
  if (req.method === "GET" && (path === "/" || path === "/index.html")) {
    return send(res, 200, "text/html; charset=utf-8", PAGE);
  }
  if (path.indexOf("/api/") === 0) {
    var auth = checkPin(req);
    if (auth !== "ok") { return json(res, auth === "locked" ? 429 : 401, { error: auth }); }
  }
  if (req.method === "GET" && path === "/api/state") { return json(res, 200, snapshot()); }
  // Camera snapshot: posted by the watcher on the Mac, readable only by the TV itself (loopback).
  if (path === "/api/photo") {
    var loopback = /127\.0\.0\.1$/.test(String(req.socket && req.socket.remoteAddress));
    if (req.method === "GET") {
      if (!loopback || !photoData) { return json(res, 404, { error: "no photo" }); }
      res.writeHead(200, { "Content-Type": "image/jpeg", "Cache-Control": "no-store", "Access-Control-Allow-Origin": "*" });
      return res.end(photoData);
    }
    if (req.method === "POST") {
      return readBody(req, function (body) {
        if (!body || typeof body.image !== "string") { return json(res, 400, { error: "invalid photo" }); }
        photoSeq += 1;
        photoData = new Buffer(body.image, "base64");
        var seconds = Math.max(5, Math.min(60, Number(body.seconds) || 15));
        state.photo = { id: photoSeq, caption: String(body.caption || "Seni görüyorum!").slice(0, 80), until: now() + seconds * 1000 };
        json(res, 200, { shown: true });
      }, MAX_PHOTO_BODY);
    }
  }
  var actions = ["/api/hide-ui", "/api/near", "/api/near-calibrate", "/api/near-calibrated", "/api/last-round", "/api/start", "/api/stop", "/api/dismiss", "/api/extend", "/api/pause", "/api/resume", "/api/nudge", "/api/game-status", "/api/screen-status", "/api/wifi"];
  if (req.method === "POST" && actions.indexOf(path) >= 0) {
    return readBody(req, function (body) {
      if (body === null) { return json(res, 400, { error: "invalid body" }); }
      if (path === "/api/start") { start(body); }
      else if (path === "/api/stop") { reset(); }
      else if (path === "/api/extend") { extend(body.minutes); }
      else if (path === "/api/pause") { pause(true); }
      else if (path === "/api/resume") { pause(false); }
      else if (path === "/api/game-status") {
        state.game = { used: Math.max(0, Number(body.used) || 0), limit: Math.max(0, Number(body.limit) || 0) };
      }
      else if (path === "/api/screen-status") {
        state.screen = { used: Math.max(0, Number(body.used) || 0), limit: Math.max(0, Number(body.limit) || 0) };
      }
      else if (path === "/api/wifi") { wifi(body.on === true || body.on === "true"); }
      else if (path === "/api/hide-ui") { state.hideUi = now(); }
      else if (path === "/api/near") { near(body.on === true || body.on === "true"); }
      else if (path === "/api/near-calibrate") { nearCalibrateSeq += 1; state.nearCalibrate = { id: nearCalibrateSeq, result: null }; }
      else if (path === "/api/near-calibrated") {
        if (state.nearCalibrate) { state.nearCalibrate.result = { ok: body.ok === true, text: String(body.text || "").slice(0, 120) }; }
      }
      else if (path === "/api/last-round") { return json(res, 200, { ok: lastRound(String(body.action || "")) }); }
      else if (path === "/api/nudge") { return json(res, 200, { shown: nudge(body), phase: pomoPhase() }); }
      else { dismiss(Number(body.id) || 0); }
      json(res, 200, snapshot());
    });
  }
  json(res, 404, { error: "not found" });
}

var onStart = function () {
  if (server) { return; }
  server = http.createServer(handle);
  server.on("error", function () { server = null; });
  server.listen(PORT, "0.0.0.0");
  tickTimer = setInterval(tick, 1000);
  stickyTimer = setInterval(stickyCheck, STICKY_CHECK_MS);
};

var onRequest = function () {};

var onExit = function () {
  clearInterval(tickTimer);
  clearInterval(stickyTimer);
  if (server) { server.close(); server = null; }
};

exports.onStart = onStart;
exports.onRequest = onRequest;
exports.onExit = onExit;

// For tests/service.test.js only (run on the Mac with `node --test`). The TV calls only the three
// functions above; nothing here is reachable over HTTP.
exports._test = {
  state: state,
  setPin: function (pin) { PIN = String(pin || ""); pinFails = {}; },
  checkPin: checkPin,
  pomodoroPlan: pomodoroPlan,
  pomoTotal: pomoTotal,
  start: start,
  extend: extend,
  reset: reset,
  tick: tick,
  lastRound: lastRound,
  lastRoundAvailable: lastRoundAvailable,
  stickyDelay: stickyDelay,
  snapshot: snapshot,
  wifi: wifi,
  setWifiReady: function (ready) { WIFI_READY = !!ready; }
};
