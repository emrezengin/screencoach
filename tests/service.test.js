// Tests for the TV service's pure logic (app/service/index.js). Run on the Mac: node --test tests/
// The service itself must stay ES5 for Tizen 5.5's Node v4; this file runs only on the Mac.
"use strict";
const { test, beforeEach, afterEach, mock } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const SERVICE = path.join(__dirname, "..", "app", "service", "index.js");
const svc = require(SERVICE)._test;
const MIN = 60000;
const START = new Date(2026, 11, 6, 20, 0, 0).getTime(); // 6 Dec 2026, 20:00 local time

function req(addr, pin) {
  return { socket: { remoteAddress: addr }, headers: pin === undefined ? {} : { "x-screencoach-pin": pin } };
}
function later(ms) { mock.timers.tick(ms); svc.tick(); }

beforeEach(() => {
  mock.timers.enable({ apis: ["Date"], now: START });
  svc.reset();
  svc.state.lastRoundDay = "";
  svc.setPin("4321");
});
afterEach(() => mock.timers.reset());

// ---- PIN ----
test("PIN: without pin.txt the API is open", () => {
  svc.setPin("");
  assert.equal(svc.checkPin(req("192.168.1.20")), "ok");
});

test("PIN: the TV's own screen (loopback) needs no PIN", () => {
  for (const addr of ["127.0.0.1", "::ffff:127.0.0.1", "::1"]) {
    assert.equal(svc.checkPin(req(addr)), "ok", addr);
  }
});

test("PIN: missing header is refused but does not count as a wrong guess", () => {
  for (let i = 0; i < 10; i++) assert.equal(svc.checkPin(req("192.168.1.20")), "pin");
  assert.equal(svc.checkPin(req("192.168.1.20", "4321")), "ok");
});

test("PIN: 5 wrong guesses lock that address for 5 minutes, then the right PIN works", () => {
  const phone = "192.168.1.20";
  for (let i = 0; i < 4; i++) assert.equal(svc.checkPin(req(phone, "0000")), "pin");
  assert.equal(svc.checkPin(req(phone, "0000")), "locked");
  assert.equal(svc.checkPin(req(phone, "4321")), "locked", "right PIN is refused while locked");
  assert.equal(svc.checkPin(req("192.168.1.30", "4321")), "ok", "other devices are not locked");
  mock.timers.tick(5 * MIN - 1000);
  assert.equal(svc.checkPin(req(phone, "4321")), "locked");
  mock.timers.tick(2000);
  assert.equal(svc.checkPin(req(phone, "4321")), "ok");
});

test("PIN: a right PIN clears earlier wrong guesses", () => {
  const phone = "192.168.1.20";
  for (let i = 0; i < 4; i++) svc.checkPin(req(phone, "0000"));
  assert.equal(svc.checkPin(req(phone, "4321")), "ok");
  for (let i = 0; i < 4; i++) assert.equal(svc.checkPin(req(phone, "0000")), "pin");
});

// ---- Pomodoro ----
test("Pomodoro: default plan is 4 x 25 min work with 5 min breaks, 115 min in total", () => {
  const p = svc.pomodoroPlan({});
  assert.deepEqual(p.segments.map((s) => s.kind), ["work", "short", "work", "short", "work", "short", "work"]);
  assert.equal(svc.pomoTotal(p), 115 * MIN);
});

test("Pomodoro: a long break follows every 4th work block, never the last one", () => {
  const p = svc.pomodoroPlan({ rounds: 8, work: 30, shortBreak: 5, longBreak: 20 });
  const kinds = p.segments.map((s) => s.kind);
  assert.equal(kinds[7], "long");
  assert.equal(kinds[kinds.length - 1], "work");
  assert.equal(kinds.filter((k) => k === "long").length, 1);
});

test("Pomodoro: bad or extreme values fall back to defaults or limits", () => {
  const p = svc.pomodoroPlan({ work: 0, shortBreak: 500, longBreak: "x", rounds: "abc" });
  assert.equal(p.rounds, 4);
  assert.equal(p.segments[0].ms, 25 * MIN);
  assert.equal(p.segments[1].ms, 60 * MIN);
  assert.equal(svc.pomodoroPlan({ work: 999 }).segments[0].ms, 120 * MIN);
});

// ---- countdown and extend ----
test("Countdown: reaching the end shows the time-is-up screen", () => {
  svc.start({ minutes: 30, mode: "corner" });
  later(30 * MIN - 1000);
  assert.equal(svc.state.finalShown, false);
  later(2000);
  assert.equal(svc.state.finalShown, true);
  assert.equal(svc.state.card.kind, "final");
});

test("Extend: adds to a running countdown", () => {
  svc.start({ minutes: 30, mode: "corner" });
  const end = svc.state.end;
  svc.extend(5);
  assert.equal(svc.state.end, end + 5 * MIN);
});

test("Extend: after time is up it restarts from now and brings the counter back", () => {
  svc.start({ minutes: 10, mode: "corner" });
  later(15 * MIN);
  assert.equal(svc.state.finalShown, true);
  svc.extend(5);
  assert.equal(svc.state.finalShown, false);
  assert.equal(svc.state.end, START + 15 * MIN + 5 * MIN);
  assert.equal(svc.state.card.kind, "corner");
});

test("Extend: nothing happens without a countdown; minutes are kept between 1 and 60", () => {
  svc.extend(5);
  assert.equal(svc.state.end, 0);
  svc.start({ minutes: 30, mode: "corner" });
  const end = svc.state.end;
  svc.extend(500);
  assert.equal(svc.state.end, end + 60 * MIN);
  svc.extend("x");
  assert.equal(svc.state.end, end + 65 * MIN);
});

test("Start: minutes are kept between 0 and 240", () => {
  svc.start({ minutes: 1000, mode: "corner" });
  assert.equal(svc.state.end, START + 240 * MIN);
});

// ---- screens that come back when closed with the remote ----
test("Time-is-up screen comes back within seconds if closed (long Back / Home)", () => {
  svc.start({ minutes: 10, mode: "corner" });
  assert.equal(svc.stickyDelay(), 10000, "running corner counter");
  later(11 * MIN);
  assert.equal(svc.state.card.kind, "final");
  assert.equal(svc.stickyDelay(), 3000, "time-is-up screen");
  svc.extend(5);
  assert.equal(svc.stickyDelay(), 10000, "after +5 min the counter is back");
  svc.reset();
  assert.equal(svc.stickyDelay(), 0, "cancelled from the phone: nothing is forced back");
});

test("Time-is-up screen in card mode also comes back; reminder cards do not", () => {
  svc.start({ minutes: 10, mode: "card" });
  assert.equal(svc.stickyDelay(), 0, "start card can be closed");
  later(11 * MIN);
  assert.equal(svc.stickyDelay(), 3000);
});

test("Study screen comes back until the study is done", () => {
  svc.start({ mode: "pomodoro", work: 1, rounds: 1 });
  assert.equal(svc.stickyDelay(), 10000);
  later(2 * MIN);
  assert.equal(svc.stickyDelay(), 0, "done screen can be closed");
});

// ---- last round ("finish this match") ----
test("Last round: only on the time-is-up screen", () => {
  svc.start({ minutes: 10, mode: "corner" });
  assert.equal(svc.lastRoundAvailable(), false);
  assert.equal(svc.lastRound("ask"), false);
});

test("Last round: ask, approve gives 10 minutes, then not again the same day", () => {
  svc.start({ minutes: 10, mode: "corner" });
  later(11 * MIN);
  assert.equal(svc.lastRoundAvailable(), true);
  assert.equal(svc.lastRound("ask"), true);
  assert.equal(svc.lastRound("ask"), false, "a waiting request cannot be repeated");
  assert.equal(svc.lastRound("approve"), true);
  assert.equal(svc.state.finalShown, false);
  assert.equal(svc.state.end, Date.now() + 10 * MIN);
  later(11 * MIN);
  assert.equal(svc.state.finalShown, true);
  assert.equal(svc.lastRoundAvailable(), false);
  assert.equal(svc.lastRound("ask"), false);
});

test("Last round: available again the next day", () => {
  svc.start({ minutes: 10, mode: "corner" });
  later(11 * MIN);
  svc.lastRound("ask");
  svc.lastRound("approve");
  mock.timers.tick(24 * 60 * MIN);
  svc.start({ minutes: 10, mode: "corner" });
  later(11 * MIN);
  assert.equal(svc.lastRoundAvailable(), true);
});

test("Last round: a denied request is not offered again on that screen", () => {
  svc.start({ minutes: 10, mode: "corner" });
  later(11 * MIN);
  svc.lastRound("ask");
  assert.equal(svc.lastRound("deny"), true);
  assert.equal(svc.state.lastRound.status, "denied");
  assert.equal(svc.lastRoundAvailable(), false);
  assert.equal(svc.state.finalShown, true);
});

test("Last round: an unanswered request expires after 2 minutes", () => {
  svc.start({ minutes: 10, mode: "corner" });
  later(11 * MIN);
  svc.lastRound("ask");
  later(2 * MIN - 1000);
  assert.equal(svc.lastRoundAvailable(), false);
  later(2000);
  assert.equal(svc.lastRoundAvailable(), true);
});

test("Last round: never in study (Pomodoro) mode", () => {
  svc.start({ mode: "pomodoro" });
  svc.state.finalShown = true;
  assert.equal(svc.lastRoundAvailable(), false);
});

// ---- guest Wi-Fi QR code ----
test("Wi-Fi QR: shows for 10 minutes and leaves a running countdown alone", () => {
  svc.setWifiReady(true);
  svc.start({ minutes: 30 });
  const end = svc.state.end;
  svc.wifi(true);
  assert.equal(svc.snapshot().wifi, true);
  assert.equal(svc.state.end, end, "countdown untouched");
  later(10 * MIN - 1000);
  assert.equal(svc.snapshot().wifi, true);
  later(2000);
  assert.equal(svc.snapshot().wifi, false, "closes itself");
});

test("Wi-Fi QR: can be closed, and stays off without wifi.png", () => {
  svc.setWifiReady(true);
  svc.wifi(true);
  svc.wifi(false);
  assert.equal(svc.snapshot().wifi, false);
  svc.setWifiReady(false);
  svc.wifi(true);
  assert.equal(svc.snapshot().wifi, false);
  assert.equal(svc.snapshot().wifiReady, false);
});

// ---- ES5 guard ----
// Tizen 5.5 runs the service on Node v4.4.3. Flag syntax and APIs that it lacks or that break the ES5 rule.
const ES6 = [
  [/=>/, "arrow function"],
  [/\blet\s/, "let"],
  [/\bconst\s/, "const"],
  [/\bclass\s/, "class"],
  [/`/, "template string"],
  [/\.\.\.[\w[{]/, "spread"],
  [/\bfor\s*\([^)]*\bof\b/, "for…of"],
  [/\b(async|await)\b/, "async/await"],
  [/\bBuffer\.(from|alloc)\b/, "Buffer.from/alloc (Node 4.5+)"],
  [/\.(includes|startsWith|endsWith|padStart|padEnd|find|findIndex)\(/, "ES2015+ string/array method"],
  [/\b(Object\.assign|Object\.values|Object\.entries|Array\.from|Array\.of)\b/, "ES2015+ helper"]
];

function es6Tokens(source) {
  const code = source
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/(^|[\s;{}()])\/\/.*$/gm, "$1")
    .replace(/"(?:[^"\\\n]|\\.)*"/g, '""');
  const found = [];
  code.split("\n").forEach((line, i) => {
    for (const [re, name] of ES6) if (re.test(line)) found.push(`${i + 1}: ${name}: ${line.trim()}`);
  });
  return found;
}

test("ES5 guard catches what it should", () => {
  assert.equal(es6Tokens("var f = (a) => a;").length, 1);
  assert.equal(es6Tokens("let a = 1;").length, 1);
  assert.equal(es6Tokens("var b = Buffer.from(x);").length, 1);
  assert.equal(es6Tokens('var s = "let => const"; // let it be').length, 0, "strings and comments are ignored");
});

test("app/service/index.js stays ES5 (Node v4 on Tizen 5.5)", () => {
  assert.deepEqual(es6Tokens(fs.readFileSync(SERVICE, "utf8")), []);
});
