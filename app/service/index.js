"use strict";
// Uyku Vakti background service (Tizen web service, ES5 for the Node v4.4.3 runtime of Tizen 5.5).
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
var UI_APP_ID = "UykuVakt01.Mesaj";
var CARD_SECONDS_DEFAULT = 15;
var REMINDER_MINUTES = [30, 15, 10, 5, 2, 1]; // card mode: reminders at these minutes left
var STICKY_HIDDEN_MS = 10000; // corner mode: reopen the counter after it has been gone this long
var STICKY_CHECK_MS = 3000;
var MAX_BODY = 8192;

var server = null;
var tickTimer = null;
var stickyTimer = null;

var state = {
  seq: 0,
  message: "",
  mode: "corner", // "corner" | "card" | "pomodoro"
  pomo: null, // pomodoro plan: { segments: [{ kind, ms }], start, pausedAt, pausedTotal, done }
  source: "hdmi", // corner mode: "hdmi" (game console) | "tv" (broadcast)
  end: 0, // countdown end (ms), 0 = no countdown
  cardSeconds: CARD_SECONDS_DEFAULT,
  pending: [],
  finalShown: false,
  hiddenSince: 0,
  card: null // { id, kind: "start"|"reminder"|"final"|"message"|"corner", until: ms or 0 }
};

function now() { return Date.now(); }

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
  state.end = 0;
  state.pending = [];
  state.finalShown = false;
  state.seq += 1;
  state.card = null;
}

function tick() {
  if (state.pomo && !state.pomo.done && pomoElapsed(state.pomo) >= pomoTotal(state.pomo)) {
    state.pomo.done = true; // the done screen stays until stopped from the phone
  }
  if (!state.end) { return; }
  var left = state.end - now();
  if (left <= 0) {
    if (!state.finalShown) {
      state.finalShown = true;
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

// Corner mode: if the counter screen is closed (Back, another app), bring it back.
function stickyCheck() {
  var keep = state.card && ((state.card.kind === "corner" && state.end && !state.finalShown) ||
    (state.card.kind === "pomodoro" && state.pomo && !state.pomo.done));
  if (!keep) {
    state.hiddenSince = 0;
    return;
  }
  tvApi("/api/v2/applications/" + UI_APP_ID, function (err, app) {
    if (err || !app) { return; }
    if (app.visible) {
      state.hiddenSince = 0;
    } else if (!state.hiddenSince) {
      state.hiddenSince = now();
    } else if (now() - state.hiddenSince >= STICKY_HIDDEN_MS) {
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
  if (body.mode === "pomodoro") { return startPomodoro(body); }
  state.message = String(body.message || "").slice(0, 200);
  state.mode = body.mode === "card" ? "card" : "corner";
  state.source = body.source === "tv" ? "tv" : "hdmi";
  state.cardSeconds = Math.max(5, Math.min(120, Number(body.cardSeconds) || CARD_SECONDS_DEFAULT));
  if (minutes > 0) {
    state.end = now() + minutes * 60000;
    if (state.mode === "corner") {
      showCard("corner", 0);
    } else {
      state.pending = REMINDER_MINUTES.filter(function (m) { return m < minutes; });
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
    state.pending = REMINDER_MINUTES.filter(function (m) { return m < leftMin; });
    if (wasFinal) { state.card = null; }
  }
}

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
    "Access-Control-Allow-Headers": "Content-Type",
    "Cache-Control": "no-store"
  });
  res.end(text);
}

function json(res, code, value) { send(res, code, "application/json; charset=utf-8", JSON.stringify(value)); }

function readBody(req, done) {
  var data = "";
  var tooBig = false;
  req.on("data", function (chunk) {
    data += chunk;
    if (data.length > MAX_BODY) { tooBig = true; req.destroy(); }
  });
  req.on("end", function () {
    if (tooBig) { return done(null); }
    try { done(data ? JSON.parse(data) : {}); } catch (e) { done(null); }
  });
}

var PAGE = "<p>Uyku Vakti</p>";
try {
  PAGE = fs.readFileSync(__dirname + "/page.html", "utf8");
} catch (e) { /* keep the fallback page */ }

function handle(req, res) {
  var path = (req.url || "/").split("?")[0];
  if (req.method === "OPTIONS") { return send(res, 204, "text/plain", ""); }
  if (req.method === "GET" && (path === "/" || path === "/index.html")) {
    return send(res, 200, "text/html; charset=utf-8", PAGE);
  }
  if (req.method === "GET" && path === "/api/state") { return json(res, 200, snapshot()); }
  var actions = ["/api/start", "/api/stop", "/api/dismiss", "/api/extend", "/api/pause", "/api/resume"];
  if (req.method === "POST" && actions.indexOf(path) >= 0) {
    return readBody(req, function (body) {
      if (body === null) { return json(res, 400, { error: "invalid body" }); }
      if (path === "/api/start") { start(body); }
      else if (path === "/api/stop") { reset(); }
      else if (path === "/api/extend") { extend(body.minutes); }
      else if (path === "/api/pause") { pause(true); }
      else if (path === "/api/resume") { pause(false); }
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
