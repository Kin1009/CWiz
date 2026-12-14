#!/usr/bin/env python3
"""Side-by-side visual comparison: original fx-92B vs exact-style 880PLUS.

Both emulators render the same 284x562 device frame, so the LCD rectangle is
cropped from each screenshot at the same coordinates and compared as an ink
mask (thresholded grayscale).  Raw colours differ (green vs grey hardware
skin), so ink-mask comparison is the meaningful metric.
"""
import json
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
ORIG = Path('/Volumes/System (USB)/tmp/algo880plus/live92b/shots')
LIVE = Path('/Volumes/System (USB)/tmp/algo880plus_exactstyle/live/evidence')
OUT = HERE / 'build/comparisons'
OUT.mkdir(parents=True, exist_ok=True)

PAIRS = [
    ('prompt', '05_algo_launch.png', '02_prompt.png'),
    ('tools', '13_tools_again.png', '03_tools.png'),
    ('arg_move5', '10_move_num5.png', '05_arg_5.png'),
    ('editor', '12_after_add_move5.png', '07_editor.png'),
]
BOX = (42, 84, 246, 166)     # LCD content rectangle in both screenshots
THRESH = 110


def mask(path):
    im = Image.open(path).convert('L').crop(BOX)
    return [[1 if im.getpixel((x, y)) < THRESH else 0
             for x in range(im.width)] for y in range(im.height)]


def render(m):
    im = Image.new('L', (len(m[0]), len(m)), 255)
    px = im.load()
    for y, row in enumerate(m):
        for x, v in enumerate(row):
            px[x, y] = 0 if v else 255
    return im


report = {}
for name, oname, lname in PAIRS:
    a = mask(ORIG / oname)
    b = mask(LIVE / lname)
    diff = sum(a[y][x] != b[y][x] for y in range(len(a)) for x in range(len(a[0])))
    ink_a = sum(sum(r) for r in a)
    ink_b = sum(sum(r) for r in b)
    inter = sum(a[y][x] & b[y][x] for y in range(len(a)) for x in range(len(a[0])))
    union = ink_a + ink_b - inter
    iou = inter / union if union else 1.0
    report[name] = {
        'original': str(ORIG / oname), 'live': str(LIVE / lname),
        'lcd_box': BOX, 'different_ink_pixels': diff,
        'original_ink': ink_a, 'live_ink': ink_b, 'ink_iou': round(iou, 4),
    }
    # side-by-side 4x zoom: original | live | difference
    scale = 4
    w, h = len(a[0]) * scale, len(a) * scale
    side = Image.new('L', (w * 3 + 16, h), 180)
    side.paste(render(a).resize((w, h), Image.NEAREST), (0, 0))
    side.paste(render(b).resize((w, h), Image.NEAREST), (w + 8, 0))
    dm = [[1 if a[y][x] != b[y][x] else 0 for x in range(len(a[0]))]
          for y in range(len(a))]
    side.paste(render(dm).resize((w, h), Image.NEAREST), (2 * w + 16, 0))
    side.save(OUT / f'{name}_compare.png')

(HERE / 'build/comparison_report.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps({k: (v['different_ink_pixels'], v['ink_iou']) for k, v in report.items()}, indent=2))
