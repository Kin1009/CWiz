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

# --- Patch the eval_call() stub into a raw BL to the FY-523A real expression
# evaluator at 0x17E86 (instruction-identical to 92B 0x16F16, 247/247 insns).
# CWiz cannot emit raw asm in a cwapp, so the stub compiled from
# `int eval_call(int a,int b){return 0x5A5A;}` is located by its distinctive
# `MOV R0,#5AH; MOV R1,#5AH; B ...` byte signature and overwritten with:
#   POP ER0        (ER0 = second arg = pointer to work-buffer-address word)
#   POP ER2        (ER2 = first arg = result buffer)
#   PUSH LR        (preserve cwapp caller return address across BL)
#   BL 0x17E86     (01 F1 86 7E : bank-1 absolute call)
#   POP PC         (return to cwapp caller, result status in ER0)
MARK = bytes([0x5A, 0x00, 0x5A, 0x01])
idx = rom.find(MARK)
if idx < 0:
    raise SystemExit('eval_call stub signature not found - build changed')
stub = idx - 12  # two (POP ER0; ST ER0,abs16) prologue instructions
SHIM = bytes([0x1E,0xF0, 0x1E,0xF2, 0xCE,0xF8, 0x01,0xF1,0x86,0x7E, 0x8E,0xF2])
rom[stub:stub+len(SHIM)] = SHIM
print('patched eval_call stub at', hex(stub), '->', SHIM.hex())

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
