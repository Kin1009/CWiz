#!/usr/bin/env python3
"""Compose a 64x13 CWII main-menu label with the system CW Text font.

Uses the real `cw-text.ttf` face from the Wiz toolchain (the same one used by
the 880 OS font table `cw_text_12.h`), rasterised with Pillow at 13 px and a
128 threshold, then centred in the 64x13 label field exactly like the built-in
`Calculate` / `Math Box` labels. Output is white background / black text, which
is what cwmode's pack_set4 expects (a ROM bit is set per dark pixel).

Usage: make_mode_label.py <out.png> [text] [font] [pairs]
  pairs: comma-separated between-letter gaps, e.g. "He:+1,Ed:+1,it:+1,or:-1,di:-1".
Default text: Hex Editor
"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out = Path(sys.argv[1])
text = sys.argv[2] if len(sys.argv) > 2 else 'Hex Editor'
pairs_spec = sys.argv[4] if len(sys.argv) > 4 else ''
font_path = Path(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else Path(
    '/Volumes/Code/Wiz/compiler/fonts/cw-text.ttf')
if not font_path.exists():
    font_path = Path('/Users/kin/Library/Fonts/cw-text.ttf')

SIZE = 11
THRESHOLD = 128
W, H = 64, 13

font = ImageFont.truetype(str(font_path), SIZE)
box = font.getbbox(text)
tw, th = box[2] - box[0], box[3] - box[1]

# Rasterise on a generous canvas, threshold, crop, then centre the ink.
# Optional between-letter gap adjustments (pairs "He:+1,or:-1,...").
gaps = {}
if pairs_spec:
    for item in pairs_spec.split(','):
        if ':' in item:
            pair, delta = item.split(':', 1)
            gaps[pair] = int(delta)
tmp = Image.new('L', (W * 2, H * 4), 0)
d = ImageDraw.Draw(tmp)
if gaps:
    x = 0.0
    for i, ch in enumerate(text):
        d.text((int(x), 0), ch, font=font, fill=255)
        x += font.getlength(ch)
        if i + 1 < len(text):
            x += gaps.get(text[i:i + 2], 0)
else:
    d.text((0, 0), text, font=font, fill=255)
tmp = tmp.point(lambda v: 255 if v >= THRESHOLD else 0)
bbox = tmp.getbbox()
ink = tmp.crop(bbox)
ix, iy = ink.size
x0 = (W - ix) // 2
y0 = (H - iy) // 2

im = Image.new('L', (W, H), 255)
im.paste(ink.convert('L').point(lambda v: 0 if v else 255), (x0, y0))
im.save(out)
im.resize((W * 6, H * 6), Image.NEAREST).save(out.with_name('label-preview.png'))
print(f'{text!r}: CW Text {SIZE}px, ink {ix}x{iy} at ({x0},{y0}) -> {out}')
