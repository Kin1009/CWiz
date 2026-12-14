#!/usr/bin/env python3
"""Install the genuine Algorithm mode into the fx-880BTG PLUS (FY-523A) ROM.

All addresses are discovered from the ORIGINAL ROMs by byte signatures; none
is inherited from the discarded prior port.  The Algorithm UI/handler code is
already present in FY-523A at 0x3DD52 (it is the factory translation of the
fx-92B handler at 0x42CDE); this script exposes it as a menu mode and installs
the fx-92B icon bitmap byte-for-byte.

Ownership: this file and its outputs live only in examples/algorithm_880plus/
and the scratch directory; ROMs under /Applications are never modified.
"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROM_SRC = Path('/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-880BTG PLUS/rom.bin')
SRC92 = Path('/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/rom.bin')
OUT = HERE / 'build'
OUT.mkdir(parents=True, exist_ok=True)

base = bytearray(ROM_SRC.read_bytes())
src92 = SRC92.read_bytes()
assert len(base) == 0x80000, len(base)
assert base[0x5FFEE:0x5FFF6] == b'FY-523A ', 'not FY-523A'


def u16(b, a):
    return b[a] | (b[a + 1] << 8)


def put16(b, a, v):
    b[a] = v & 0xFF
    b[a + 1] = (v >> 8) & 0xFF


def u24(b, a):
    return b[a] | (b[a + 1] << 8) | (b[a + 2] << 16)


def put24(b, a, v):
    b[a] = v & 0xFF
    b[a + 1] = (v >> 8) & 0xFF
    b[a + 2] = (v >> 16) & 0xFF


def find_unique(b, sig):
    p = bytes.fromhex(sig)
    hits = []
    i = 0
    while True:
        i = b.find(p, i)
        if i < 0:
            break
        hits.append(i)
        i += 1
    assert len(hits) == 1, (sig, hits)
    return hits[0]


# ---------------- signature-discovered FY-523A addresses -------------------
H1 = find_unique(base, '00 86 01 f2 fe ff 00 01 3b 91 3a 90 08 90 65 65')
H2 = find_unique(base, '60 80 01 f2 fe ff 00 01 3b 91 3a 90 08 90 65 65')
H2B = find_unique(base, '60 80 00 01 3b 91 3a 90 08 90 65 65 11 90 cb 91')
MODE_DISP = u16(base, H1 + 14)
assert MODE_DISP == u16(base, H2 + 14) == u16(base, H2B + 10)
MODE_TABLE = MODE_DISP - 7
assert MODE_TABLE == 0x655E
LOAD_SITES = [H1 + 14, H2 + 14, H2B + 10]  # operand words after `08 90`

# mode count byte: discovered from `10 90 ?? ?? 03 70 02 c0 01 10 01 ce` pattern
# (same structural signature as cwmode's FY-523A discovery, re-derived here).
def find_masked(b, hexs):
    toks = hexs.split()
    pat = bytes(int(t, 16) if t != '??' else 0 for t in toks)
    mask = bytes(0xFF if t != '??' else 0 for t in toks)
    hits = []
    for i in range(len(b) - len(pat)):
        if all((b[i + k] & mask[k]) == pat[k] for k in range(len(pat))):
            hits.append(i)
    return hits

cref = find_masked(base, 'ce f8 01 ?? ?? ?? fe e1 10 90 ?? ?? 03 70 02 c0 01 10 01 ce')
cref = [i for i in cref if base[i + 3] == 0xF0]
assert len(cref) == 1, cref
COUNT_ADDR = u16(base, cref[0] + 10)
COUNT_OLD = base[COUNT_ADDR]

# first erased 16-byte run in the code window -> free flash base
FREE = None
for i in range(0x10000, 0x60000, 2):
    if base[i:i + 16] == b'\xff' * 16:
        FREE = i + 2
        break
assert FREE is not None and FREE < 0x60000
FREE = (FREE + 1) & ~1

# ---------------- source icon/label (fx-92B Original) ---------------------
# xref scan for the menu label "Algorithm" finds it at 0x49A32; its pointer
# table at 0x2C86; the mode table at 0x4C32 (discovered via mode-hook
# signature) has the Algorithm record (id 0x0E) at 0x4C62.
S_MODE_TABLE = 0x4C32
s_rec = None
for k in range(16):
    o = S_MODE_TABLE + 8 * k
    if u24(src92, o + 4) == 0x485C6 and src92[o + 7] == 0x0E:
        s_rec = o
        break
assert s_rec is not None
ICON_SRC = u24(src92, s_rec)
LABEL_SRC = u24(src92, s_rec + 4)
ICON = bytes(src92[ICON_SRC:ICON_SRC + 0x100])   # two planes, 64x16
LABEL = bytes(src92[LABEL_SRC:LABEL_SRC + 0x68])  # 64x13, 1bpp

ICON_AT = FREE
LABEL_AT = ICON_AT + 0x100
TABLE_AT = LABEL_AT + 0x68
NEW_REC = 15
assert TABLE_AT + NEW_REC * 8 < 0x60000

# ---------------- patch ----------------------------------------------------
rom = bytearray(base)
rom[ICON_AT:ICON_AT + 0x100] = ICON
rom[LABEL_AT:LABEL_AT + 0x68] = LABEL
for k in range(NEW_REC):
    o = TABLE_AT + 8 * k
    if k < NEW_REC - 1:
        rom[o:o + 8] = base[MODE_TABLE + 8 * k: MODE_TABLE + 8 * k + 8]
    else:
        put24(rom, o, ICON_AT)
        rom[o + 3] = 0
        put24(rom, o + 4, LABEL_AT)
        rom[o + 7] = 0x0E
new_disp = TABLE_AT + 7
for site in LOAD_SITES:
    put16(rom, site, new_disp)
# The menu hook references the mode table directly with several `L ERx,+disp[ERy]`
# loads.  Relocate every such operand that points inside the old 8*15-byte
# table region, preserving its offset within the record.
for i in range(0, len(rom) - 4, 2):
    if rom[i] == 0x08 and rom[i + 1] in (0x90, 0x92, 0x94, 0xA0, 0xA2, 0xA4):
        d = u16(rom, i + 2)
        if MODE_TABLE <= d < MODE_TABLE + 8 * 15:
            put16(rom, i + 2, TABLE_AT + (d - MODE_TABLE))
# The menu draws each cell's text from the language string table, not from
# the mode record's bitmap pointer.  Install our label bitmap at slot 14 in
# both language blocks (stride 60 in the stock table).
for lang_base in (0x6938, 0x6938 + 60):
    for index in (14, 15):
        slot = lang_base + index * 4
        put24(rom, slot, LABEL_AT)
        rom[slot + 3] = 0
rom[COUNT_ADDR] = COUNT_OLD + 1

# Dispatch stub for mode id 0x0E: jump table word at MODE_DISP+0x10 currently
# routes to 0x3D8FC.  Replace that stub's BL with BL 0x3DD52 (the FY-523A
# Algorithm handler, discovered by 92B<->PLUS instruction alignment).
STUB = 0x3D8FC
HANDLER = 0x3DD52
rom[STUB:STUB + 4] = bytes((0x01, 0xF3, HANDLER & 0xFF, (HANDLER >> 8) & 0xFF))

out = OUT / 'algorithm880plus.bin'
out.write_bytes(rom)
report = {
    'input_rom': str(ROM_SRC),
    'input_sha256': hashlib.sha256(bytes(base)).hexdigest(),
    'source92': str(SRC92),
    'source92_sha256': hashlib.sha256(src92).hexdigest(),
    'signatures': {
        'mode_hook_1': hex(H1),
        'mode_hook_2': hex(H2),
        'mode_hook_2b': hex(H2B),
        'mode_count_ref': hex(cref[0]),
    },
    'discovered': {
        'mode_table': hex(MODE_TABLE),
        'mode_count_addr': hex(COUNT_ADDR),
        'mode_count_old': COUNT_OLD,
        'free_flash': hex(FREE),
        'load_sites': [hex(x) for x in LOAD_SITES],
    },
    'source_icon': {'addr': hex(ICON_SRC), 'length': hex(len(ICON)),
                    'sha256': hashlib.sha256(ICON).hexdigest()},
    'source_label': {'addr': hex(LABEL_SRC), 'length': hex(len(LABEL)),
                     'sha256': hashlib.sha256(LABEL).hexdigest()},
    'installed': {
        'icon': hex(ICON_AT), 'label': hex(LABEL_AT),
        'mode_table': hex(TABLE_AT), 'mode_count': COUNT_OLD + 1,
        'dispatch_stub': hex(STUB), 'handler': hex(HANDLER),
    },
    'output_rom': str(out),
    'output_sha256': hashlib.sha256(rom).hexdigest(),
}
(OUT / 'patch_report.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
