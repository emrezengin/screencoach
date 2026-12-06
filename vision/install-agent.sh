#!/bin/zsh
# Installs (or updates) the camera watcher as a macOS LaunchAgent that starts at login.
# macOS does not let background agents read ~/Documents, so the runtime lives in
# ~/Library/Application Support/UykuVakti and this script copies the code and settings there.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
RT="$HOME/Library/Application Support/UykuVakti"
PLIST="$HOME/Library/LaunchAgents/com.uykuvakti.watcher.plist"

mkdir -p "$RT/bin" "$RT/weights"
cp "$SRC/watcher.py" "$SRC/start.sh" "$RT/"
cp "$SRC/bin/go2rtc" "$RT/bin/"
for f in .env go2rtc.yaml yolo11n.pt yolo11n-pose.pt yolov8s-worldv2.pt; do
  [ -f "$SRC/$f" ] && cp "$SRC/$f" "$RT/"
done
[ -f "$SRC/../weights/clip/ViT-B-32.pt" ] && mkdir -p "$RT/weights/clip" && cp -n "$SRC/../weights/clip/ViT-B-32.pt" "$RT/weights/clip/" || true
[ -f "$RT/state.json" ] || { [ -f "$SRC/state.json" ] && cp "$SRC/state.json" "$RT/"; } || true

if [ ! -x "$RT/.venv/bin/python" ]; then
  python3 -m venv "$RT/.venv"
  "$RT/.venv/bin/pip" install -q --upgrade pip
  "$RT/.venv/bin/pip" install -q ultralytics requests "git+https://github.com/ultralytics/CLIP.git"
fi
# Keep ultralytics downloads (CLIP) next to the runtime.
"$RT/.venv/bin/yolo" settings weights_dir="$RT/weights" sync=False > /dev/null

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.uykuvakti.watcher</string>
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

launchctl bootout "gui/$(id -u)/com.uykuvakti.watcher" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "installed: $RT (log: $RT/watcher.log)"
