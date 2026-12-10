"""Contact sheet of a rendered flight: one frame per film second (t = 0, 1, 2 ...), tiled, labelled with the time.
usage: python3 contact.py <frames_dir> <out.jpg> [cols]   (frame f shows t = (f-1)/24; labels are on the sheet only)"""
import glob
import os
import sys

from PIL import Image, ImageDraw, ImageFont

FPS = 24
d, out = sys.argv[1], sys.argv[2]
cols = int(sys.argv[3]) if len(sys.argv) > 3 else 8
have = sorted(int(os.path.basename(p)[:5]) for p in glob.glob(os.path.join(d, "[0-9][0-9][0-9][0-9][0-9].png")))
last = have[-1]
picks = [1 + FPS * s for s in range((last - 1) // FPS + 1)]
missing = [f for f in picks if f not in have]
if missing:
    raise SystemExit(f"missing frames {missing}")
w, h = Image.open(os.path.join(d, f"{picks[0]:05d}.png")).size
rows = (len(picks) + cols - 1) // cols
sheet = Image.new("RGB", (cols * w, rows * h), (20, 20, 24))
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", max(12, h // 10))
dr = ImageDraw.Draw(sheet)
for i, f in enumerate(picks):
    x, y = (i % cols) * w, (i // cols) * h
    sheet.paste(Image.open(os.path.join(d, f"{f:05d}.png")).convert("RGB"), (x, y))
    dr.text((x + 5, y + 3), f"{(f - 1) / FPS:.0f}s", fill=(255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0))
sheet.save(out, quality=88)
print(f"[contact] {len(picks)} frames ({cols}x{rows}) -> {out}")
