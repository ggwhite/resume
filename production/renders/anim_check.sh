#!/bin/bash
# Story animation key-frame check (not the film): the 3 story stop windows every 6th frame, the frame each side of
# every story window, a few port / overview / pier frames; 50% (640x360), 16 samples, one Blender run under locked.sh.
# usage: anim_check.sh [out_dir]   (default production/renders/anim-check; log <out_dir>.log)
R="$(cd "$(dirname "$0")" && pwd)"
OUT=$(mkdir -p "${1:-$R/anim-check}" && cd "${1:-$R/anim-check}" && pwd)
cd "$R/../blender" || exit 1
# env WINDOWS / EXTRA override the windows and the single frames (e.g. WINDOWS="409:517" EXTRA="408,518")
L=""
for w in ${WINDOWS:-217:325 409:517 601:709 793:901}; do
  for ((f=${w%:*}; f<=${w#*:}; f+=6)); do L="$L,$f"; done
done
L="$L,${EXTRA:-216,326,408,518,600,710,792,902,1,25,49,73,97,121,985,1033,1081}"
"$R/locked.sh" "$OUT.log" /opt/homebrew/bin/blender -b --factory-startup --python-exit-code 1 --python world.py -- \
  --film --frame-list "${L#,}" --res-pct 50 --samples 16 --out "$OUT"
