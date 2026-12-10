#!/usr/bin/env python3
"""Contact sheets of the story key-frame check (anim_check.sh): one sheet per story stop window, every 6th frame,
labelled with the frame number and story phase (labels on the sheet only), plus one sheet of the seam-side frames.
usage: python3 story_sheets.py [dir]   (default production/renders/anim-check -> <dir>/<stop>-sheet.jpg)"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
d = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "anim-check")
WINDOWS = {"gate": (217, 325), "port": (409, 517), "workshop": (601, 709), "lighthouse": (793, 901)}
SEAMS = [216, 217, 325, 326, 408, 409, 517, 518, 600, 601, 709, 710, 792, 793, 901, 902]
EXTRA = {"overview-pier": [1, 25, 49, 73, 97, 121, 985, 1033, 1081]}


def sheet(frames, out, label, cols=5):
    w, h = Image.open(os.path.join(d, f"{frames[0]:05d}.png")).size
    rows = (len(frames) + cols - 1) // cols
    sh = Image.new("RGB", (cols * w, rows * h), (20, 20, 24))
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", max(12, h // 14))
    dr = ImageDraw.Draw(sh)
    for i, f in enumerate(frames):
        x, y = (i % cols) * w, (i // cols) * h
        sh.paste(Image.open(os.path.join(d, f"{f:05d}.png")).convert("RGB"), (x, y))
        dr.text((x + 6, y + 4), label(f), fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
    sh.save(out, quality=88)
    print(f"[sheet] {len(frames)} frames -> {out}")


only = sys.argv[2].split(",") if len(sys.argv) > 2 else None
for stop, (a, b) in WINDOWS.items():
    if only and stop not in only:
        continue
    third = (b - a) / 3
    sheet(list(range(a, b + 1, 6)), os.path.join(d, f"{stop}-sheet.jpg"),
          lambda f, a=a, third=third: f"f{f}  phase {min(3, int((f - a) / third) + 1)}")
sheet(SEAMS, os.path.join(d, "seams-sheet.jpg"), lambda f: f"f{f}", cols=4)
for k, fr in EXTRA.items():
    sheet(fr, os.path.join(d, f"{k}-sheet.jpg"), lambda f: f"f{f}", cols=5 if len(fr) > 4 else 4)
