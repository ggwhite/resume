#!/usr/bin/env python3
"""Cut the continuous take at the stop windows (FLIGHT_STOPS in blender/world.py) and encode the scroll clips.
Adapted from snacky-isle-site production/renders/encode.py (desktop only).

  stop i = frames of [start_i, end_i]        -> public/flight/<key>.mp4
  conn i = frames of [end_i, start_{i+1}]    -> public/flight/conn-<i+1>.mp4
Neighbouring clips share their boundary frame, so every seam is frame-identical by construction.
Posters: the first frame of each stop -> public/flight/<key>.webp.

usage: python3 encode.py [frames_dir]   (default production/renders/desk)"""
import ast
import os
import subprocess
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.normpath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(SITE, "public", "flight")
FPS = 24
CRF, GOP = 24, 8
src = open(os.path.join(HERE, "..", "blender", "world.py"), encoding="utf-8").read()
STOPS = None
for nd in ast.parse(src).body:
    if isinstance(nd, ast.Assign) and getattr(nd.targets[0], "id", "") == "FLIGHT_STOPS":
        STOPS = ast.literal_eval(nd.value)
assert STOPS


def frame(t):
    return int(round(t * FPS)) + 1


def segments():
    segs = []
    for i, (key, a, b) in enumerate(STOPS):
        segs.append((key, frame(a), frame(b)))
        if i + 1 < len(STOPS):
            segs.append((f"conn-{i + 1}", frame(b), frame(STOPS[i + 1][1])))
    return segs


def encode(fdir):
    os.makedirs(OUT, exist_ok=True)
    bad = 0
    for key, f0, f1 in segments():
        missing = [f for f in range(f0, f1 + 1) if not os.path.exists(os.path.join(fdir, f"{f:05d}.png"))]
        if missing:
            print(f"[skip] {key}: {len(missing)} frames missing (first {missing[0]})")
            bad += 1
            continue
        out = os.path.join(OUT, f"{key}.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-start_number", str(f0),
                        "-i", os.path.join(fdir, "%05d.png"), "-frames:v", str(f1 - f0 + 1),
                        "-vf", "scale=1280:720:flags=lanczos", "-an",
                        "-c:v", "libx264", "-preset", "slow", "-crf", str(CRF), "-pix_fmt", "yuv420p",
                        "-g", str(GOP), "-keyint_min", str(GOP), "-sc_threshold", "0", "-r", str(FPS),
                        "-movflags", "+faststart", out], check=True)
        print(f"[enc] {os.path.relpath(out, SITE)} frames {f0}-{f1} ({f1 - f0 + 1}) {os.path.getsize(out) / 1e6:.2f} MB")
        if not key.startswith("conn-"):
            # Homebrew ffmpeg has no libwebp
            Image.open(os.path.join(fdir, f"{f0:05d}.png")).convert("RGB").resize((1280, 720), Image.LANCZOS).save(
                os.path.join(OUT, f"{key}.webp"), "WEBP", quality=80, method=6)
    return bad


if __name__ == "__main__":
    sys.exit(1 if encode(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "desk")) else 0)
