#!/bin/zsh
# Builds the camera speaker sounds: a short chime (the same pattern as on the TV) followed by a Turkish message
# spoken by macOS's offline voice "Yelda". Output: vision/sounds/<kind>.wav (git-ignored; Apple voice output).
set -e
cd "$(dirname "$0")"
mkdir -p sounds
TMP=$(mktemp -d)
VOICE=${VOICE:-Yelda}

# tone FILE "freq:start:len freq:start:len ..."  -> mono 48 kHz WAV
tone() {
  local out=$1; shift
  local inputs=() filters=() i=0
  for spec in ${=1}; do
    local f=${spec%%:*} rest=${spec#*:}; local st=${rest%%:*} len=${rest#*:}
    inputs+=(-f lavfi -i "sine=frequency=$f:duration=$len:sample_rate=48000")
    filters+=("[$i]afade=t=out:st=$(( len * 0.6 )):d=$(( len * 0.4 )),adelay=$(( st * 1000 )),volume=0.6[a$i]")
    i=$((i + 1))
  done
  local mix=""; for ((j = 0; j < i; j++)); do mix+="[a$j]"; done
  ffmpeg -loglevel error -y "${inputs[@]}" -filter_complex "${(j:;:)filters};${mix}amix=inputs=$i:normalize=0" -ac 1 "$out"
}

make() {
  local kind=$1 notes=$2 text=$3
  tone "$TMP/$kind-chime.wav" "$notes"
  say -v "$VOICE" -o "$TMP/$kind-say.aiff" "$text"
  ffmpeg -loglevel error -y -i "$TMP/$kind-chime.wav" -f lavfi -t 0.3 -i anullsrc=r=48000:cl=mono -i "$TMP/$kind-say.aiff" \
    -filter_complex "[2]aresample=48000[s];[0][1][s]concat=n=3:v=0:a=1" -ac 1 -ar 48000 "sounds/$kind.wav"
  echo "sounds/$kind.wav"
}

make phone     "1320:0:0.09 1320:0.16:0.09 1320:0.32:0.09 1760:0.48:0.18" "Telefonu bırak lütfen. Uzun süredir telefondasın, biraz ara ver."
make absent    "880:0:0.55 587:0.6:0.8"                                  "Masaya dön, ders zamanı."
make sleep     "523:0:0.18 659:0.18:0.18 784:0.36:0.18 1047:0.54:0.45"    "Uyuma! Kalk, biraz esne ve derse devam et."
make gameStart "784:0:0.14 1175:0.16:0.3"                                "Oyun süresi başladı. İyi eğlenceler!"
make close     "660:0:0.2 660:0.3:0.2 660:0.6:0.2 440:0.9:0.5"         "Ekrana çok yakınsın. Lütfen biraz geri çekil."
make gameOver  "392:0:0.35 370:0.4:0.35 349:0.8:0.35 330:1.2:0.9"        "Oyun süresi bitti. Kolu bırakma zamanı."
rm -rf "$TMP"
