#!/usr/bin/env python3
"""Finalize the EY-023B cwapp ROM.

1. Install the exact fx-92B two-plane 64x16 icon (icon_planes.bin, derived
   pixel-for-pixel from the original 92B page-2 menu screenshot) in the free
   flash window 0x5C812/0x5C892 and retarget the EY-023B mode's two icon
   pointers (0x54DF8/0x54DFC) to it.  cwmode leaves those pointers aimed at a
   blank all-black bitmap on this ROM, which rendered as a solid block.
2. Patch eval_call()'s compiled stub into a raw BL to the EY-023B REAL
   expression evaluator at 0x17E56 (behaviourally equivalent to 92B 0x16F16;
   see docs/ALGORITHM_880_EY023B.md for the differential-equivalence proof).
"""
import hashlib
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
rom = bytearray((HERE / 'build/algorithm_cwapp.bin').read_bytes())
icon = (HERE / 'icon_planes.bin').read_bytes()
assert len(icon) == 0x100

# --- EY-023B icon placement ------------------------------------------------
# cwmode writes the new mode's two 24-bit icon-plane pointers at 0x54DF8 /
# 0x54DFC.  On EY-023B (unlike FY-523A) it leaves them pointing at a blank
# 0xFF-derived all-black bitmap (0x54C28 / 0x54CA8), so the menu shows a solid
# block.  Store the exact icon in the free erased window at 0x5C812/0x5C892
# and retarget the two pointers to it.
AT = int(os.environ.get('ALGO_ICON_ADDR', '0x5C812'), 0)
rom[AT:AT + 0x100] = icon
ICON_PTRS = (0x54DF8, 0x54DFC)
for plane, ptr in enumerate(ICON_PTRS):
    addr = AT + plane * 0x80
    rom[ptr:ptr + 3] = bytes([addr & 0xFF, (addr >> 8) & 0xFF, (addr >> 16) & 0xFF])
print('icon destination', hex(AT), 'pointers retargeted at',
      [hex(p) for p in ICON_PTRS])

# --- Retarget the three inlined cwapp MENU/HOME key checks for EY-023B.
#     The stock cwapp runtime probes MENU at KO=0x10/KI=0x80 (scan 24, the
#     fx-92B EY-007A HOME position).  EY-023B (like FY-523A) has HOME at
#     KO=0x01/KI=0x40; with the stock probe the app exits on the first key()
#     call and the TOOLS key is never seen.  This is the identical three-site
#     retarget the compiler applies to --target cwapp_880plus; the cwapp_cwii
#     target does not apply it because EY-007A differs.  Live evidence in
#     docs/ALGORITHM_880_EY023B.md.
MENU_SIG = bytes([0x5E, 0xF0, 0x5E, 0xF2, 0x5E, 0xF4, 0x10, 0x02,
                  0x11, 0x92, 0x46, 0xF0, 0x80, 0x03])
menu_sites = []
pos = 0
while True:
    i = rom.find(MENU_SIG, pos)
    if i < 0:
        break
    rom[i + 6] = 0x01
    rom[i + 12] = 0x40
    menu_sites.append(hex(i))
    pos = i + len(MENU_SIG)
if len(menu_sites) != 3:
    raise SystemExit(f'expected 3 MENU-check sites, found {len(menu_sites)}: {menu_sites}')
print('retargeted MENU checks at', menu_sites)

# --- Patch eval_call() stub: POP ER0; POP ER2; PUSH LR; BL 0x17E56; POP PC.
#     The compiled stub is int eval_call(int,int){return 0x5A5A;} located by
#     its distinctive MOV R0,#5AH; MOV R1,#5AH signature.
MARK = bytes([0x5A, 0x00, 0x5A, 0x01])
idx = rom.find(MARK)
if idx < 0:
    raise SystemExit('eval_call stub signature not found - build changed')
stub = idx - 12  # two (POP ER0; ST ER0,abs16) prologue instructions
EVAL = 0x17E56
# bank-1 absolute BL encoding: 01 F1 <lo> <hi>
SHIM = bytes([0x1E, 0xF0, 0x1E, 0xF2, 0xCE, 0xF8,
              0x01, 0xF1, EVAL & 0xFF, (EVAL >> 8) & 0xFF,
              0x8E, 0xF2])
rom[stub:stub + len(SHIM)] = SHIM
print('patched eval_call stub at', hex(stub), '-> BL', hex(EVAL), SHIM.hex())

out = HERE / 'build/algorithm_final.bin'
out.write_bytes(rom)
final = {
    'target': 'cwapp_cwii (NORMAL fx-880BTG EY-023B)',
    'icon_source': 'icon_planes.bin (from fx-92B screenshot 03_pd2.png)',
    'icon_destination': hex(AT),
    'icon_pointers': [hex(p) for p in ICON_PTRS],
    'icon_sha256': hashlib.sha256(icon).hexdigest(),
    'installed_sha256': hashlib.sha256(bytes(rom[AT:AT + 0x100])).hexdigest(),
    'evaluator_bl': hex(EVAL),
    'menu_check_retarget': menu_sites,
    # Linker summary: "slot 1 Algorithm entry 60008 38240 bytes".
    'payload_size': 38240,
    'payload_origin': '0x60008',
    'output_sha256': hashlib.sha256(rom).hexdigest(),
}
(HERE / 'build/final_report.json').write_text(json.dumps(final, indent=2) + '\n')
print(json.dumps(final, indent=2))
