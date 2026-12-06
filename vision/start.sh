#!/bin/zsh
# Starts go2rtc and the study watcher on this Mac and keeps the Mac awake while they run.
# Stop with Ctrl+C.
cd "$(dirname "$0")"
./bin/go2rtc -config go2rtc.yaml > go2rtc.log 2>&1 &
GO2RTC=$!
trap 'kill $GO2RTC 2>/dev/null' EXIT INT TERM
sleep 2
exec caffeinate -i .venv/bin/python watcher.py "$@"
