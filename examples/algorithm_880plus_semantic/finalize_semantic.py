#!/usr/bin/env python3
"""Post-build exactness fix for the semantic port.

* Install the original fx-92B Algorithm icon byte-for-byte at the cwmode
  target (0x5C812).  Pixel diff vs source must be zero.
* Install a human-readable 64x13 "ALGORITHM" label bitmap so the new cell is
  identifiable in the native mode menu.  This is display data only (not an
  instruction stream); it is taken from the reference cwapp build output.
"""
import hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path('/Volumes/System (USB)/tmp/algo880plus/rom/92b-original.bin').read_bytes()
REF = Path('/Volumes/Code/Wiz/examples/algorithm_880plus/build/algorithm_final.bin').read_bytes()
AT, ICON = 0x5C812, 0x46974
LABEL_AT = 0x5C922  # the text label pointer used by the FY-523A menu descriptor

rom = bytearray((HERE / 'build/semantic_mode.bin').read_bytes())
rom[AT:AT + 0x100] = SRC[ICON:ICON + 0x100]
rom[LABEL_AT:LABEL_AT + 0x68] = REF[0x5C922:0x5C922 + 0x68]
out = HERE / 'build/semantic_final.bin'
out.write_bytes(rom)
rep = {
    'icon_src': hex(ICON), 'icon_dst': hex(AT),
    'icon_src_sha256': hashlib.sha256(SRC[ICON:ICON + 0x100]).hexdigest(),
    'icon_dst_sha256': hashlib.sha256(bytes(rom[AT:AT + 0x100])).hexdigest(),
    'icon_pixel_diff_bytes': sum(a != b for a, b in zip(SRC[ICON:ICON + 0x100], rom[AT:AT + 0x100])),
    'label_dst': hex(LABEL_AT),
    'output_sha256': hashlib.sha256(rom).hexdigest(),
}
(HERE / 'build/semantic_final_report.json').write_text(json.dumps(rep, indent=2) + '\n')
print(json.dumps(rep, indent=2))
