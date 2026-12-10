#!/bin/bash
# usage: locked.sh <log> <cmd...>   run cmd under the shared render lock; log ends with a [done] / [fail] line.
# Fairness (director fix 2026-12-09): a job that renders in chunks used to grab the lock again at once after each
# chunk (waiters poll every 20 s), so one episode could keep it for hours. Now, at release we write .render.last;
# if the same job name released less than 90 s ago, it backs off 60 s first so a waiting job gets the lock.
LOCK=/Users/white/github/snacky-isle/spike/video/.render.lock
LAST=/Users/white/github/snacky-isle/spike/video/.render.last
log=$1; shift
name="resume"
me="$name $$"
if [ -f "$LAST" ]; then read -r lname lt < "$LAST" || true
  if [ "$lname" = "$name" ] && [ $(( $(date +%s) - ${lt:-0} )) -lt 90 ]; then sleep 60; fi; fi
until mkdir "$LOCK" 2>/dev/null; do sleep 20; done
echo "$me $(date '+%F %T')" > "$LOCK/owner"
cleanup() { if [ "$(cut -d' ' -f1-2 "$LOCK/owner" 2>/dev/null)" = "$me" ]; then echo "$name $(date +%s)" > "$LAST"; rm -f "$LOCK/owner"; rmdir "$LOCK"; fi; }
trap cleanup EXIT
echo "lock $(date '+%T') $*" >> "$log"
if "$@" >> "$log" 2>&1; then echo "[done] $(date '+%T') $*" >> "$log"; else echo "[fail] $(date '+%T') $*" >> "$log"; exit 1; fi
