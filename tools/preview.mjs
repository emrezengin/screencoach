// Renders the TV screen (app/index.html) in desktop Chrome at 1920x1080 for README screenshots.
// A mock of the TV service answers on 127.0.0.1:8899 with a fixed state, and a tiny stub stands in
// for the Tizen API. Usage: node tools/preview.mjs <work|break|done|corner|nudge|final|final-small|near> <out.png>
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { execFile } from "node:child_process";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const [scene = "work", out = "preview.png"] = process.argv.slice(2);
const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const MIN = 60000;
const segments = [];
for (let i = 1; i <= 4; i++) {
  segments.push({ kind: "work", ms: 25 * MIN, round: i });
  if (i < 4) segments.push({ kind: "short", ms: 5 * MIN, round: i });
}
const elapsed = {
  work: 30 * MIN + 10 * MIN + 18000, // 2nd round, 14:42 left
  nudge: 30 * MIN + 10 * MIN + 18000,
  break: 25 * MIN + 2 * MIN + 35000, // first short break, 2:25 left
  done: 115 * MIN,
}[scene];

function state() {
  const base = { seq: 2, message: "", source: "hdmi", finished: false, serverNow: Date.now(), address: "TV_IP" };
  if (scene === "final" || scene === "final-small") {
    return { ...base, mode: "corner", message: "Oyun süresi", end: Date.now() - 5000, left: 0, finished: true,
      finishedAt: Date.now() - 5000, powerOff: true, style: scene === "final" ? "big" : "small",
      nextStep: "Dişler → kitap → uyku", lastRound: null, lastRoundAvailable: true, lastRoundMinutes: 10,
      pomo: null, card: { id: 3, kind: "final", until: 0 } };
  }
  if (scene === "near") {
    return { ...base, mode: "corner", message: "Uyku vaktine", end: Date.now() + 9 * MIN, left: 9 * MIN, near: true,
      pomo: null, card: { id: 2, kind: "corner", until: 0 } };
  }
  if (scene === "corner") {
    return { ...base, mode: "corner", message: "Uyku vaktine", end: Date.now() + 4 * MIN + 12000, left: 4 * MIN + 12000,
      pomo: null, card: { id: 2, kind: "corner", until: 0 } };
  }
  return { ...base, mode: "pomodoro", message: "Odaklan, sen yaparsın!", end: 0, left: 0,
    pomo: { segments, rounds: 4, elapsed, paused: false, done: scene === "done" }, card: { id: 2, kind: "pomodoro", until: 0 },
    nudge: scene === "nudge" ? { id: 1, kind: "phone", text: "Telefonu bırak, derse odaklan!", until: Date.now() + 20000 } : null };
}

let html = "";
const server = createServer((req, res) => {
  if (req.url.startsWith("/api/")) {
    res.writeHead(200, { "Content-Type": "application/json", "Access-Control-Allow-Origin": "*" });
    return res.end(JSON.stringify(state()));
  }
  res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
  res.end(html);
}).listen(8899, "127.0.0.1");

// Stub only what the page touches; the corner scene gets a neutral backdrop instead of HDMI video.
const stub = `<script>window.tizen={application:{getCurrentApplication:()=>({exit(){}}),launchAppControl(){}},
ApplicationControl:function(){},systeminfo:{getPropertyValue(){}},tvwindow:{show(){},hide(){},setSource(){},getSource(){}},
tvinputdevice:{registerKey(){}},tvchannel:{}};</script>
<style>html.corner{background:linear-gradient(135deg,#1d3557,#457b9d 40%,#e9c46a) !important}</style>`;
const source = readFileSync(join(root, "app/index.html"), "utf8");
// Desktop Chrome draws CSS that the TV (Chromium 69) ignores; flag the known traps before rendering.
const css = source.replace(/\/\*[\s\S]*?\*\//g, "");
for (const [pattern, name] of [[/(^|[;{\s])inset\s*:/, "inset"], [/(^|[;{\s])gap\s*:/, "gap"]]) {
  if (pattern.test(css)) console.warn(`warning: app/index.html uses "${name}", which Tizen 5.5 (Chromium 69) does not support`);
}
html = source.replace("<head>", "<head>" + stub);

// Chrome runs asynchronously so this process can keep answering the page's requests.
execFile("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080",
  "--virtual-time-budget=5000", "--screenshot=" + out, "http://127.0.0.1:8899/",
], { timeout: 60000 }, (err) => {
  server.close();
  if (err) { console.error(err.message); process.exitCode = 1; } else { console.log("saved", out); }
});
