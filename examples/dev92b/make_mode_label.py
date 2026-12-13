#!/usr/bin/env python3
"""Compose a 64x13 CWII main-menu label using the calculator's OWN font.

Glyphs and their advance widths are lifted from the stock fx-92B menu-name
bitmaps (Calculate, Statistics, ...), so the pixels match the built-in apps
exactly.  Text is centered the same way the firmware centers its labels:
the rendered ink is centered at x ~= 30.5 in the 64px field, with the glyph
top aligned to row 0 of the 13px label.

Output is a 64x13 PNG, white background / black text, which is what cwmode's
pack_set4 expects (a ROM bit is set for each dark pixel).

Usage: make_mode_label.py <stock-rom> <out.png> [text]
"""
import sys
from pathlib import Path
from PIL import Image

rom = Path(sys.argv[1]).read_bytes()
out = Path(sys.argv[2])
text_arg = sys.argv[3] if len(sys.argv) > 3 else 'HexEdit'

WORDS = [
    (0x4CC82, 'Calculate'),
    (0x49B74, 'Statistics'),
    (0x4F3C0, 'Spreadsheet'),
    (0x4A4AA, 'Table'),
    (0x480BA, 'Equation'),
    (0x4A2B2, 'Ratio'),
    (0x49CA8, 'Algorithm'),
    (0x461B4, 'Math Box'),
]

glyphs = {}
for addr, word in WORDS:
    cols = [any(rom[addr + y*8 + x//8] & (0x80 >> (x % 8)) for y in range(13))
            for x in range(64)]
    runs = []
    st = None
    for x, v in enumerate(cols + [False]):
        if v and st is None:
            st = x
        if not v and st is not None:
            runs.append((st, x - 1))
            st = None
    if len(runs) != len(word.replace(' ', '')):
        # dotted glyphs (i, j) split into two runs in some labels; skip those
        continue
    chars = word.replace(' ', '')
    for i, ch in enumerate(chars):
        start, _ = runs[i]
        advance = (runs[i+1][0] - start) if i + 1 < len(runs) else 7
        x0 = max(0, start - 1)
        rows = []
        for y in range(13):
            rows.append([bool(rom[addr + y*8 + (x0+c)//8] & (0x80 >> ((x0+c) % 8)))
                         for c in range(7)])
        glyphs[ch] = (rows, advance, 1)

# Compose at a provisional origin, then centre the visible ink at x=30.5.
text = ''.join(ch for ch in text_arg if ch in glyphs)
if not text:
    raise SystemExit('no glyphs could be composed from the stock ROM')

ink = []
x = 0
for ch in text:
    rows, advance, bearing = glyphs[ch]
    for y, row in enumerate(rows):
        for c, bit in enumerate(row):
            if bit:
                ink.append((x + c, y))
    x += advance

minx = min(p[0] for p in ink)
maxx = max(p[0] for p in ink)
miny = min(p[1] for p in ink)
shift_x = round(30.5 - (minx + maxx) / 2) - minx
shift_y = -miny

im = Image.new('L', (64, 13), 255)
px = im.load()
x = 0
for ch in text:
    rows, advance, _ = glyphs[ch]
    for y, row in enumerate(rows):
        for c, bit in enumerate(row):
            gx, gy = x + c + shift_x, y + shift_y
            if bit and 0 <= gx < 64 and 0 <= gy < 13:
                px[gx, gy] = 0
    x += advance

im.save(out)
im.resize((64*6, 13*6), Image.NEAREST).save(Path(out).with_name('label-preview.png'))
print(f'{text}: centred ink x={minx+shift_x}..{maxx+shift_x}, '
      f'label written to {out}')
