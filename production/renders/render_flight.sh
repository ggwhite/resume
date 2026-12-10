#!/bin/bash
# Render the whole flight in chunks (desktop only, 1280x720 base); each chunk takes the shared render lock on its own
# (locked.sh), so other projects can interleave. Resumable: world.py skips frames that already exist.
# usage: render_flight.sh [out_dir]   (default production/renders/desk; log: <out_dir>.log, last line [done] flight / [fail] ...)
# env:   CH=120 (frames per chunk)  SAMPLES=24  PCT=100 (% of 1280x720)  STEP=1 (every Nth frame, preview)
# preview: CH=1081 PCT=25 SAMPLES=8 STEP=4 render_flight.sh production/renders/preview
R="$(cd "$(dirname "$0")" && pwd)"
OUT=$(mkdir -p "${1:-$R/desk}" && cd "${1:-$R/desk}" && pwd)
cd "$R/../blender" || exit 1
N=$(python3 -c "import re;s=open('world.py').read();print(int(round(float(re.search(r'^FILM_LENGTH = ([0-9.]+)', s, re.M).group(1))*24))+1)")
CH=${CH:-120}
SAMPLES=${SAMPLES:-24}
PCT=${PCT:-100}
STEP=${STEP:-1}
LOG="$OUT.log"
echo "[flight] N=$N chunk=$CH samples=$SAMPLES pct=$PCT step=$STEP out=$OUT start $(date '+%F %T')" >> "$LOG"
for ((a=1; a<=N; a+=CH)); do
  b=$((a+CH-1)); ((b>N)) && b=$N
  if ! "$R/locked.sh" "$LOG" /opt/homebrew/bin/blender -b --factory-startup --python-exit-code 1 --python world.py -- \
      --film --frames "$a-$b" --step "$STEP" --res-pct "$PCT" --samples "$SAMPLES" --out "$OUT"; then
    echo "[fail] flight chunk $a-$b $(date '+%F %T')" >> "$LOG"; exit 1
  fi
done
echo "[done] flight $(date '+%F %T')" >> "$LOG"
