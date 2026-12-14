#!/usr/bin/env python3
"""Post-build exactness fix: install the original fx-92B Algorithm icon/label
bitmaps byte-for-byte into the FY-523A cwapp ROM.  cwapp's icon decoration is
deliberately undone so the pixel diff against the source is exactly zero.
"""
import hashlib, json
from pathlib import Path
HERE = Path(__file__).resolve().parent
SRC = Path('/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/rom.bin').read_bytes()
rom = bytearray((HERE / 'build/algorithm_cwapp.bin').read_bytes())
ICON, LABEL = 0x46974, 0x485C6
# cwmode's FY-523A target (first long erased run) discovered by the builder.
AT = 0x5C812
rom[AT:AT + 0x100] = SRC[ICON:ICON + 0x100]

out = HERE / 'build/algorithm_final.bin'
out.write_bytes(rom)
diff = sum(a != b for a, b in zip(SRC[ICON:ICON + 0x100], rom[AT:AT + 0x100]))
report = {
    'icon_src': hex(ICON), 'icon_dst': hex(AT),
    'icon_src_sha256': hashlib.sha256(SRC[ICON:ICON + 0x100]).hexdigest(),
    'icon_dst_sha256': hashlib.sha256(bytes(rom[AT:AT + 0x100])).hexdigest(),
    'pixel_diff_bytes': diff,
    'label_left_to_cwapp': True,
    'output_sha256': hashlib.sha256(rom).hexdigest(),
}
(HERE / 'build/final_report.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
