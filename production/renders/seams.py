#!/usr/bin/env python3
"""Seam check: the last decoded frame of each clip vs the first decoded frame of the next clip in the chain
(overview, conn-1, gate, ..., conn-5, pier). Both come from the same rendered PNG, so the PSNR should be high
(only encoder loss). Adapted from snacky-isle-site production/renders/seams.py.
usage: python3 seams.py   (exit 1 if any seam < 35 dB)"""
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

from encode import OUT, segments

MIN_DB = 35.0
CHAIN = [key for key, _, _ in segments()]


def grab(path, which, tmp):
    out = os.path.join(tmp, os.path.basename(path) + which + ".png")
    if which == "first":
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-frames:v", "1", out]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", path, "-update", "1", out]
    subprocess.run(cmd, check=True)
    return np.asarray(Image.open(out).convert("RGB"), dtype=np.float64)


def psnr(a, b):
    mse = np.mean((a - b) ** 2)
    return 99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse)


low = 0
with tempfile.TemporaryDirectory() as tmp:
    for a, b in zip(CHAIN, CHAIN[1:]):
        p = psnr(grab(os.path.join(OUT, f"{a}.mp4"), "last", tmp), grab(os.path.join(OUT, f"{b}.mp4"), "first", tmp))
        low += p < MIN_DB
        print(f"seam {a:>10} -> {b:<10} PSNR {p:5.1f} dB{'  LOW' if p < MIN_DB else ''}")
sys.exit(1 if low else 0)
