#!/usr/bin/env python3
"""Generate the fx-92B hex-editor mode icon (64x16, two-plane CWII artwork).

Default sketch: the editor's own 6x8 Wiz font renders "AD 20"; an inverse-video
rectangle with ~2px overflow covers the first byte "AD", exactly like the
inverse-selected cell in the hex editor.  Use --grid for the earlier memory
grid design.

Firmware pack_set3 encodes: white pixel -> no bits, black -> both planes,
dark gray -> plane 0.  Usage: make_mode_icon.py <out.png> [--grid]
"""
import re
import sys
from pathlib import Path
from PIL import Image

out = Path(sys.argv[1])
mode = 'grid' if '--grid' in sys.argv else 'hex'
W, H = 64, 16
WHITE, GRAY, BLACK = 255, 85, 0
im = Image.new('L', (W, H), WHITE)
px = im.load()

# --- the Wiz 6x8 font, verbatim from compiler/src/font6x8.hpp -------------
src = Path('/Volumes/Code/Wiz/compiler/src/font6x8.hpp').read_text()
body = src.split('FONT6X8[] = {', 1)[1].split('};', 1)[0]
FONT = [int(x, 0) for x in re.findall(r'0x[0-9A-Fa-f]+', body)]


def glyph(ch):
    return FONT[(ord(ch) - 32) * 8:(ord(ch) - 32) * 8 + 8]


def draw_char(ch, x, y, color):
    g = glyph(ch)
    for row in range(8):
        for col in range(6):
            if g[row] & (0x80 >> col) and 0 <= x + col < W and 0 <= y + row < H:
                px[x + col, y + row] = color


if mode == 'hex':
    cell_w = 6
    total = len('AD 20') * cell_w
    x0 = (W - total) // 2

    def draw_row(text, y, start=0, maxrows=8):
        for i, ch in enumerate(text):
            g = glyph(ch)
            for row in range(min(maxrows, 8)):
                for col in range(6):
                    if g[row] & (0x80 >> col):
                        xx, yy = x0 + (start + i) * cell_w + col, y + row
                        if 0 <= xx < W and 0 <= yy < H:
                            px[xx, yy] = BLACK

    # second row starts at y=10 (blank y=9 below the taller box); its bottom
    # font row is omitted so both rows fit in 16px
    draw_row('B9 A7', 10, maxrows=6)
    draw_row('20', 1, start=3)   # unselected byte of the first row

    # inverse box: 1px clear margin on every side of AD, entirely inside icon
    ax0, ax1 = x0 - 1, x0 + 2 * cell_w - 1
    ay0, ay1 = 0, 8
    for y in range(ay0, ay1 + 1):
        for x in range(max(0, ax0), min(W, ax1 + 1)):
            px[x, y] = BLACK
    # AD drawn one row lower with all 7 ink rows: 1px clear margin above and
    # below inside the box (y=0..8), blank y=9 before the B9 row.
    for i, ch in enumerate('AD'):
        g = glyph(ch)
        for row in range(7):
            for col in range(6):
                if g[row] & (0x80 >> col):
                    px[x0 + i * cell_w + col, 1 + row] = WHITE
else:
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
    rect(21, 1, 42, 13, GRAY)
    for y0 in (3, 6, 9, 12):
        for x0 in (23, 33):
            rect(x0, y0, x0 + 8, y0 + 1, GRAY)
            px[x0 + 2, y0 + 1] = BLACK
            px[x0 + 6, y0 + 1] = BLACK
    fill(23, 6, 31, 7, BLACK)
    for x in range(24, 31):
        px[x, 6] = WHITE

im.save(out)
im.resize((W * 8, H * 8), Image.NEAREST).save(out.with_name('icon-preview.png'))
print(f'icon ({mode}) written to {out}')
