#!/bin/zsh
# Installs (or updates) the camera watcher as a macOS LaunchAgent that starts at login.
# macOS does not let background agents read ~/Documents, so the runtime lives in
# ~/Library/Application Support/ScreenCoach and this script copies the code and settings there.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
RT="$HOME/Library/Application Support/ScreenCoach"
PLIST="$HOME/Library/LaunchAgents/com.screencoach.watcher.plist"

mkdir -p "$RT/bin" "$RT/weights"
cp "$SRC/watcher.py" "$SRC/rules.py" "$SRC/tv_power.py" "$SRC/notify.py" "$SRC/start.sh" "$RT/"
cp "$SRC/bin/go2rtc" "$RT/bin/"
for f in .env tv-token.txt go2rtc.yaml yolo11n.pt yolo11n-pose.pt yolov8s-worldv2.pt; do
  [ -f "$SRC/$f" ] && cp "$SRC/$f" "$RT/"
done
[ -f "$SRC/../weights/clip/ViT-B-32.pt" ] && mkdir -p "$RT/weights/clip" && cp -n "$SRC/../weights/clip/ViT-B-32.pt" "$RT/weights/clip/" || true
# Speaker sounds go to a path without spaces (go2rtc hands it to ffmpeg on a command line).
[ -d "$SRC/sounds" ] || "$SRC/make_sounds.sh"
mkdir -p "$HOME/Library/Caches/ScreenCoach/sounds" && cp "$SRC"/sounds/*.wav "$HOME/Library/Caches/ScreenCoach/sounds/"
[ -f "$RT/state.json" ] || { [ -f "$SRC/state.json" ] && cp "$SRC/state.json" "$RT/"; } || true

if [ ! -x "$RT/.venv/bin/python" ]; then
  python3 -m venv "$RT/.venv"
  "$RT/.venv/bin/python" -m pip install -q --upgrade pip
  "$RT/.venv/bin/python" -m pip install -q ultralytics requests python-miio "git+https://github.com/ultralytics/CLIP.git"
fi
"$RT/.venv/bin/python" -c "import samsungtvws" 2>/dev/null || "$RT/.venv/bin/python" -m pip install -q samsungtvws
# Keep ultralytics downloads (CLIP) next to the runtime.
"$RT/.venv/bin/python" -c "from ultralytics import settings; settings.update(weights_dir='$RT/weights', sync=False)"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.screencoach.watcher</string>
  <key>ProgramArguments</key>
  <array><string>/bin/zsh</string><string>$RT/start.sh</string></array>
  <key>WorkingDirectory</key><string>$RT</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>StandardOutPath</key><string>$RT/watcher.log</string>
  <key>StandardErrorPath</key><string>$RT/watcher.log</string>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)/com.screencoach.watcher" 2>/dev/null || true
# bootstrap right after bootout fails with "Bad request" while the old job is still going away; retry.
started=0
err=""
for i in 1 2 3 4 5; do
  sleep 2
  if err="$(launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>&1)"; then started=1; break; fi
done
if [ "$started" != 1 ]; then
  echo "error: the watcher was copied to $RT but did not start (launchctl bootstrap: $err)" >&2
  exit 1
fi
echo "installed: $RT (log: $RT/watcher.log)"
