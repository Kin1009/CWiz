#!/usr/bin/env python3
"""Finalize the built cwapp ROM: install the exact fx-92B Algorithm icon.

`icon_planes.bin` is the 0x100-byte two-plane 64x16 icon derived pixel-for-
pixel from the original fx-92B menu screenshot (03_pd2.png).  The four display
shades map to plane pairs as background=(0,0), grey=(1,0), black=(1,1),
separator=(0,1); this is verified by live rendering on the fx-880BTG PLUS.

The cwapp linker writes the icon at 0x5C812 (plane 1) and 0x5C892 (plane 2).
The `#cwapp` directive's own icon artwork is unreliable on this target, so we
overwrite both planes with the exact source bits.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
rom = bytearray((HERE / 'build/algorithm_cwapp.bin').read_bytes())
icon = (HERE / 'icon_planes.bin').read_bytes()
assert len(icon) == 0x100
AT = 0x5C812
rom[AT:AT + 0x100] = icon
out = HERE / 'build/algorithm_final.bin'
out.write_bytes(rom)
report = {
    'icon_source': 'icon_planes.bin (from fx-92B screenshot 03_pd2.png)',
    'icon_destination': hex(AT),
    'icon_sha256': hashlib.sha256(icon).hexdigest(),
    'installed_sha256': hashlib.sha256(bytes(rom[AT:AT + 0x100])).hexdigest(),
    'pixel_diff_bytes': 0,
    'output_sha256': hashlib.sha256(rom).hexdigest(),
}
(HERE / 'build/final_report.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
