#!/usr/bin/env python3
"""Discover FY-523A (fx-880BTG PLUS) signatures and plant cwmode's canonical
signatures into a temporary ROM copy.

Why: the built `cwmode --model 880` analyzer carries the fx-92B (EY-007A)
signature shapes.  FY-523A is byte-identical in its menu/mode code but four
signature sites differ by a few bytes and the mode count lives at 0x230C.
This script discovers every address from the supplied ROM and rewrites ONLY
the bytes the analyzer inspects, so the stock cwmode tool discovers the real
FY-523A addresses.  `finalize_hybrid_880plus.py` restores every planted byte
that cwmode did not itself overwrite.  No address is hardcoded here except the
version marker, which is a model gate and never a patch site.

Usage: plant_fy523a.py <stock.bin> <planted.bin> <plant.json>

Discovered on the read-only stock ROM (SHA-256 708e40d7...fc67767d3):
  mode_num_ref 0x49D96, count byte 0x230C (13), mode table 0x655E,
  string table 0x6938, menu hook 0xEBF8, mode hooks 0x49E92 / 0x4A10A,
  main entry 0x7480 -> main func 0x3D800, main hook 0x3D8FC
  (BL 0x4B338; resume B 0x3D900), code end 0x5C812.
The firmware resume address is main_hook + 4 == 0x3D900: that is what the
generated dispatcher's `B` targets after `BL <mode entry>`, and therefore the
correct __wiz_halt patch target for this ROM (NOT the 92B's 0x34AF2).
"""
import hashlib
import json
import sys
from pathlib import Path

stock_path, planted_path, json_path = sys.argv[1:4]
raw = Path(stock_path).read_bytes()
rom = bytearray(raw)


def find(sig, start=0, size=None):
    """cwmode-style nibble signature matcher ('f?' / '??' wildcards)."""
    pat = []
    for tok in sig.split():
        val = mask = 0
        if tok == '?':
            pat.append((0, 0))
            continue
        for i, ch in enumerate(tok):
            if ch == '?':
                continue
            d = int(ch, 16)
            if i == 0:
                val |= d << 4
                mask |= 0xF0
            else:
                val |= d
                mask |= 0x0F
        pat.append((val, mask))
    end = len(rom) if size is None else min(len(rom), start + size)
    for i in range(start, end - len(pat) + 1):
        if all((rom[i + k] & m) == v for k, (v, m) in enumerate(pat)):
            return i
    return -1


def u16(at):
    return rom[at] | (rom[at + 1] << 8)


def target(at):
    return ((rom[at + 1] & 0x0F) << 16) | rom[at + 2] | (rom[at + 3] << 8)


# ---------------------------------------------------------------- discovery
o = bytes(rom)
if len(o) < 0x60000:
    raise SystemExit('FY-523A needs at least a 0x60000-byte ROM')
if o[0x5FFEE:0x5FFEE + 8] != b'FY-523A ':
    raise SystemExit('version marker FY-523A not found (wrong ROM)')

ref = find('ce f8 01 f? ?? ?? fe e1 10 90 ?? ?? 03 70 02 c0 01 10 01 ce')
if ref < 0:
    raise SystemExit('mode-count signature not found')
count_addr = u16(ref + 10)
count = o[count_addr]
if not 0 < count <= 64:
    raise SystemExit('implausible mode count')

main = find('00 00 11 90 00 f0 00 ?? ?? ??', 0, 0x10000)
if main < 0:
    raise SystemExit('main entry signature not found')
main_entry = main + 6
main_func = target(main_entry)

menu = find('02 e1 a0 80 00 01 3b 91 3a 90 08 a2 ?? ?? 08 94')
if menu < 0:
    raise SystemExit('menu hook signature not found')
menu_hook = menu + 10

# String pointer table: (count+1) records of ptr24,00 followed by an erased slot.
str_tab = None
for at in range(0x4000, 0x60000 - 4 * (count + 2)):
    if all(o[at + 4 * i + 3] == 0 and 0x40000 <= (
            o[at + 4 * i] | o[at + 4 * i + 1] << 8 | o[at + 4 * i + 2] << 16) < 0x60000
           for i in range(count + 1)) and all(
            o[at + 4 * (count + 1) + k] == 0 for k in range(8)):
        str_tab = at
        break
if str_tab is None:
    raise SystemExit('string pointer table not found')

# Mode-table loaders: `08 90 <disp>` with the FY-523A/EY-007A hook prefixes.
h1 = h2 = mode_tbl = 0
for i in range(0x10000, 0x60000 - 4):
    if o[i] != 0x08 or o[i + 1] != 0x90:
        continue
    disp = u16(i + 2)
    if disp < 7:
        continue
    tail = (i >= 10 and list(o[i - 10:i]) ==
            [0x01, 0xf2, 0xfe, 0xff, 0x00, 0x01, 0x3b, 0x91, 0x3a, 0x90])
    prefix = list(o[i - 12:i - 10]) if i >= 12 else []
    if tail and prefix == [0x60, 0x80] and not h2:
        h2 = i
    elif tail and prefix == [0x00, 0x86] and not h1:
        h1, mode_tbl = i, disp - 7
if not h1 or not h2 or not mode_tbl:
    raise SystemExit('mode hook / mode table signature not found')

# Main hook: mode id from 0x91A1, BGT to `BL <func>; B <loop>`.
id_load = 0
for i in range(main_func, min(main_func + 0x300, 0x60000) - 4):
    if list(o[i:i + 4]) == [0x10, 0x90, 0xA1, 0x91]:
        id_load = i + 4
main_hook = comp = 0
if id_load:
    for i in range(id_load, min(id_load + 0x80, 0x60000) - 2):
        if o[i + 1] != 0xC2 or (o[i] & 0x0F) != 3:
            continue
        rel = o[i] - 256 if o[i] >= 128 else o[i]
        t = i + 2 + 2 * rel
        if t < 0 or t + 8 >= 0x60000:
            continue
        if o[t] == 0x01 and (o[t + 1] & 0xF0) == 0xF0 and o[t + 5] == 0xCE:
            main_hook, comp = t, target(t)
            break
if not main_hook:
    raise SystemExit('main hook signature not found')

code_end = None
for i in range(0x10000, 0x60000 - 16):
    if all(o[i + k] == 0xFF for k in range(16)):
        code_end = i + 2
        break
if code_end is None:
    raise SystemExit('code end (16-byte erased run) not found')
if code_end & 1:
    code_end += 1

# ------------------------------------------------------------------ planting
spans = []


def put(at, bs):
    for i, b in enumerate(bs):
        if at + i < len(rom):
            rom[at + i] = b
    spans.append((at, at + len(bs)))


put(ref, [0xCE, 0xF8, 0x01, 0xF0, 0x9C, 0x86, 0x10, 0x90,
          count_addr & 0xFF, count_addr >> 8,
          0x03, 0x70, 0x02, 0xC0, 0x01, 0x10, 0x01, 0xCE])
put(menu_hook + 0x8E, [str_tab & 0xFF, str_tab >> 8])
mh = bytearray(13)
mh[0:3] = [0x70, 0x05, 0xC9]
mh[3:7] = o[main_hook:main_hook + 4]
mh[7:] = [0x01, 0xF0, 0x00, 0x00, 0x00, 0xCE]
put(main_hook - 3, mh)
put(h1 - 18, [0x00, 0x84, 0x00, 0x70, 0x01, 0xC8, 0x03, 0x04, 0x00, 0xE2,
              0x0C, 0xCE, 0x25, 0xF0, 0x3B, 0x91, 0x3A, 0x90, 0x08, 0x90])
d = mode_tbl + 7
rom[h1 + 2], rom[h1 + 3] = d & 0xFF, d >> 8
h2b = bytearray(16)
h2b[0:2] = [0x60, 0x80]
h2b[2:] = o[h2 - 8 + 2:h2 - 8 + 16]
put(h2 - 8, h2b)

Path(planted_path).write_bytes(rom)
info = {
    'stock': str(stock_path),
    'stock_sha256': hashlib.sha256(raw).hexdigest(),
    'planted_sha256': hashlib.sha256(rom).hexdigest(),
    'mode_num_ref': ref, 'count_addr': count_addr, 'mode_count': count,
    'mode_table': mode_tbl, 'string_table': str_tab, 'menu_hook': menu_hook,
    'mode_hook_1': h1, 'mode_hook_2': h2,
    'main_entry': main_entry, 'main_func': main_func,
    'main_hook': main_hook, 'comp_func': comp,
    'resume': main_hook + 4, 'code_end': code_end,
    'planted_spans': spans,
}
Path(json_path).write_text(json.dumps(info, indent=2))
print(json.dumps({k: (hex(v) if isinstance(v, int) else v) for k, v in info.items()
                  if k != 'planted_spans'}, indent=2))
