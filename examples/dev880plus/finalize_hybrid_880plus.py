#!/usr/bin/env python3
"""Turn the cwmode-patched FY-523A ROM into the final hybrid ROM.

Steps (all addresses come from plant_fy523a.py's JSON, none hardcoded):
  1. Restore every planted signature byte that cwmode did not itself overwrite.
  2. Overlay the flat compiled program at 0x6 (stock 6-byte reset vector kept).
  3. Patch the program's __wiz_halt self-branch to B <resume> (main_hook + 4),
     so returning from main() resumes the firmware main loop / native menu.
  4. Restore the firmware mode-count byte clobbered by the overlay to the value
     cwmode wrote (stock count + 1).

Usage: finalize_hybrid_880plus.py <stock> <planted> <cwmode-out> <prog.bin> \
                                  <plant.json> <out.bin> <descriptor.json>
"""
import hashlib
import json
import sys
from pathlib import Path

(stock_path, planted_path, cw_path, prog_path,
 json_path, out_path, desc_path) = sys.argv[1:8]

stock = Path(stock_path).read_bytes()
planted = Path(planted_path).read_bytes()
cw = bytearray(Path(cw_path).read_bytes())
prog = Path(prog_path).read_bytes()
info = json.loads(Path(json_path).read_text())
resume = int(info['resume'])
count_addr = int(info['count_addr'])
count_after = cw[count_addr]  # cwmode's incremented count (stock + 1)

# 1. Undo planted bytes the patcher did not overwrite.
changed = {i for i in range(len(planted)) if cw[i] != planted[i]}
restored = 0
for a, b in info['planted_spans']:
    for i in range(a, b):
        if i not in changed:
            cw[i] = stock[i]
            restored += 1

# 2. Overlay the flat program, preserving the stock reset vector.
cw[0x6:0x6 + len(prog) - 6] = prog[6:]

# 3. Find and patch __wiz_halt (self-branch `B self`) to B <resume>.
halt = None
for a in range(0, len(prog) - 4, 2):
    if prog[a] == 0 and prog[a + 1] == 0xF0 and (prog[a + 2] | (prog[a + 3] << 8)) == a:
        halt = a
        break
if halt is None:
    raise SystemExit('__wiz_halt self-branch not found in program')
br = bytes([0x00, 0xF0 | ((resume >> 16) & 0x0F),
            resume & 0xFF, (resume >> 8) & 0xFF])
cw[halt:halt + 4] = br

# 4. Restore the mode-count byte the overlay clobbered.
cw[count_addr] = count_after

out = bytes(cw)
Path(out_path).write_bytes(out)
desc = {
    'stock_sha256': hashlib.sha256(stock).hexdigest(),
    'planted_sha256': hashlib.sha256(planted).hexdigest(),
    'cwmode_pre_sha256': hashlib.sha256(Path(cw_path).read_bytes()).hexdigest(),
    'program_sha256': hashlib.sha256(prog).hexdigest(),
    'final_sha256': hashlib.sha256(out).hexdigest(),
    'final_size': len(out),
    'halt_addr': halt,
    'halt_patch': br.hex(' ').upper(),
    'resume': resume,
    'count_addr': count_addr,
    'count_after': count_after,
    'planted_bytes_restored': restored,
    'mode_entry': 0xA8,
    'mode_id': 'E1',
    **{k: v for k, v in info.items() if k not in
       ('planted_spans', 'planted_sha256', 'stock_sha256', 'stock')},
}
Path(desc_path).write_text(json.dumps(desc, indent=2))
print(json.dumps({k: (hex(v) if isinstance(v, int) and k in
                      ('halt_addr', 'resume', 'count_addr', 'main_hook',
                       'mode_table', 'string_table', 'code_end',
                       'main_entry', 'main_func', 'mode_num_ref',
                       'comp_func', 'menu_hook', 'mode_hook_1',
                       'mode_hook_2') else v)
                  for k, v in desc.items()}, indent=2))
