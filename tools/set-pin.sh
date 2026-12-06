#!/bin/bash
# Sets the PIN of the phone page.
#   tools/set-pin.sh          asks for a PIN (4-8 digits)
#   tools/set-pin.sh --random  makes a random 6-digit PIN and prints it
# Writes app/service/pin.txt (packaged into the TV app) and SCREENCOACH_PIN in vision/.env
# (and in the installed watcher's copy). Both files are git-ignored.
# After changing the PIN, reinstall the TV app and restart the watcher (see README).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RT="$HOME/Library/Application Support/ScreenCoach"

if [ "${1:-}" = "--random" ]; then
  PIN="$(python3 -c 'import secrets; print(f"{secrets.randbelow(10**6):06d}")')"
  echo "Yeni PIN: $PIN"
else
  read -r -s -p "PIN (4-8 rakam): " PIN; echo
  read -r -s -p "Tekrar: " PIN2; echo
  [ "$PIN" = "$PIN2" ] || { echo "PIN'ler aynı değil."; exit 1; }
fi
[[ "$PIN" =~ ^[0-9]{4,8}$ ]] || { echo "PIN 4-8 rakam olmalı."; exit 1; }

umask 077
printf '%s\n' "$PIN" > "$ROOT/app/service/pin.txt"

set_env() {
  local file="$1"
  [ -f "$file" ] || return 0
  if grep -q '^SCREENCOACH_PIN=' "$file"; then
    python3 - "$file" "$PIN" <<'PY'
import sys, pathlib
p = pathlib.Path(sys.argv[1])
lines = [("SCREENCOACH_PIN=" + sys.argv[2]) if l.startswith("SCREENCOACH_PIN=") else l
         for l in p.read_text(encoding="utf-8").splitlines()]
p.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
  else
    printf '\nSCREENCOACH_PIN=%s\n' "$PIN" >> "$file"
  fi
}
set_env "$ROOT/vision/.env"
set_env "$RT/.env"
echo "PIN kaydedildi. TV uygulamasını yeniden kurun ve izleyiciyi yeniden başlatın."
