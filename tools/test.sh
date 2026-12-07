#!/bin/sh
# Runs every check that needs no TV, PS5 or camera. Uses only Node and Python's standard library.
#   tools/test.sh
set -e
cd "$(dirname "$0")/.."
echo "== syntax"
node --check app/service/index.js
python3 -m py_compile vision/rules.py vision/watcher.py vision/tv_power.py vision/notify.py
echo "== TV service (node --test)"
node --test tests/
echo "== camera watcher rules (unittest)"
python3 -m unittest discover -s tests -p 'test_*.py'
