#!/usr/bin/env python3
"""Generate a 64x16 CWII main-menu icon in the same two-tone pixel style as the
stock fx-92B mode icons (Calculate, Table, Math Box, ...).

The icon is a small memory/hex grid with one inverse-selected cell.  Firmware
icons are two 1bpp bit-planes packed by cwmode's pack_set3: a white pixel (255)
sets no bits, black (0) sets both, dark gray (85) sets plane 0.  The artwork is
centred in the same 22px-wide band used by the built-in icons.

Usage: make_mode_icon.py <out.png>
"""
import sys
from pathlib import Path
from PIL import Image

out = Path(sys.argv[1])
WHITE, GRAY, BLACK = 255, 85, 0
im = Image.new('L', (64, 16), WHITE)
px = im.load()

# Outer frame: 22px wide, centred (x=21..42), 13px tall (y=1..13)
def rect(x0, y0, x1, y1, color):
    for x in range(x0, x1 + 1):
        px[x, y0] = color
        px[x, y1] = color
    for y in range(y0, y1 + 1):
        px[x0, y] = color
        px[x1, y] = color

def fill(x0, y0, x1, y1, color):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            px[x, y] = color

rect(21, 1, 42, 13, GRAY)          # memory chip / grid frame
# two columns x four rows of byte cells
col_x = [(23, 31), (33, 41)]
row_y = [(3, 4), (6, 7), (9, 10), (12, 13)]
for r, (y0, y1) in enumerate(row_y):
    for c, (x0, x1) in enumerate(col_x):
        for x in range(x0, x1 + 1):
            px[x, y0] = GRAY
            px[x, y1] = GRAY
        for y in range(y0, y1 + 1):
            px[x0, y] = GRAY
            px[x1, y] = GRAY
        # a couple of lit bits inside each cell
        px[x0 + 2, y0 + 1] = BLACK
        px[x1 - 2, y0 + 1] = BLACK

# inverse-selected cell (the editor cursor), matching the editor's inverse glyph
fill(23, 6, 31, 7, BLACK)
for x in range(24, 31):
    px[x, 6] = WHITE

im.save(out)
im.resize((64 * 8, 16 * 8), Image.NEAREST).save(Path(out).with_name('icon-preview.png'))
print('icon written to', out)
