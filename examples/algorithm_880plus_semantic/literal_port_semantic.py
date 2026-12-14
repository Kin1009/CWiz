#!/usr/bin/env python3
"""Literal, instruction-by-instruction translation of the fx-92B Algorithm
mode into fx-880BTG PLUS flash.  Addresses/mappings re-derived from originals.
Instruction boundaries come from the canonical nxu16 decoder, so no data byte
can be mistaken for a branch.
"""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, '/Volumes/Code/Wiz/firmware-re/fx580/tools')
import nxu16

HERE = Path('/Volumes/Code/Wiz/examples/algorithm_880plus_semantic')
DATA = Path('/Volumes/System (USB)/tmp/algo880plus')  # read-only evidence base
S = (Path('/Volumes/System (USB)/tmp/algo880plus/rom/92b-original.bin')).read_bytes()
T = (Path('/Volumes/System (USB)/tmp/algo880plus/rom/880plus-original.bin')).read_bytes()
BASE = 0x60000
TAB38 = 0xFC00
TAB52 = 0xFC30  # segment 6: fully executable on CWII

SEGMENTS = [
    ('core',     0x42CDE, 0x282),
    ('h_BBF8',   0x0BBF8, 0x46),
    # 0x2B276 is the live Algorithm key/render loop.  Its FY "match" 0x3E29E
    # agrees only on a generic 13-insn prologue then diverges completely, so
    # NO equivalent exists -> copy the source body literally (0x37E bytes).
    ('h_2B276',  0x2B276, 0x37E),
    ('h_21802',  0x21802, 0x1088),
    ('tab_38DC', 0x038DC, 0x2A),
    ('tab_52AE', 0x052AE, 0x10),
    # Small no-equivalent callees (verified: no unique FY factory sequence).
    ('cp_063BE', 0x063BE, 0x8), ('cp_063C6', 0x063C6, 0x6),
    ('cp_08304', 0x08304, 0xC), ('cp_08B98', 0x08B98, 0x18),
    ('cp_08BB4', 0x08BB4, 0x12), ('cp_0BF12', 0x0BF12, 0x12),
    ('cp_0DC10', 0x0DC10, 0xE), ('cp_0E550', 0x0E550, 0x6),
    ('cp_1FFC8', 0x1FFC8, 0x28), ('cp_1FFD2', 0x1FFD2, 0x1E),
    ('cp_22DA8', 0x22DA8, 0x4), ('cp_26396', 0x26396, 0x20),
    ('cp_26E64', 0x26E64, 0xA), ('cp_27578', 0x27578, 0x12),
    ('cp_313D8', 0x313D8, 0x4), ('cp_32A00', 0x32A00, 0x8),
    ('cp_373C2', 0x373C2, 0x4), ('cp_3A8D8', 0x3A8D8, 0x1E),
    ('cp_3FBEC', 0x3FBEC, 0x8), ('cp_3FF86', 0x3FF86, 0x12),
]
_used = sum(x[2] for x in SEGMENTS)
_exec_functions = json.loads((DATA / 'live92b/evidence/executed_functions.json').read_text())['functions']
_exec_map = json.loads((DATA / 'reports/insn_equiv_fast.json').read_text()) if (DATA / 'build/executed_map.json').exists() else {}
for _x in _exec_functions:
    _a = int(_x, 16)
    if _x in _exec_map or _a in (0x42CDE, 0x0BBF8): continue
    _p, _n = _a, 0
    while _p < len(S) - 2 and _n < 1200:
        _i = nxu16.decode(S, _p); _n += 1; _p += _i.size
        if _i.mnemonic in ('RT', 'POP PC'): break
    if 0 < _p - _a < 0x1200 and _used + (_p - _a) < 0xF000:
        _used += _p - _a
        SEGMENTS.append((f'ex_{_a:05X}', _a, _p - _a))

MANUAL = {
    0x0869C: 0x09A6E,   # ENTER  - byte-exact body in FY-523A
    0x086A4: 0x09A76,   # LEAVE  - byte-exact body in FY-523A
    0x22F38: 0x29958,   # getkey - BL target in FY-523A key loop 0x3DD6A
    0x33C3E: 0x0A494,   # byte-exact 16-byte prefix
    0x36CCC: 0x3FFDC,   # byte-exact 24-byte prefix
    0x34FC8: 0x3DD52,   # normalized 8-insn match (factory-translated handler)
    0x09630: 0x3DD52,   # plus 0x4F622 (translated 0x42F02) calls 0x3DD52 here
}
# unique normalized-instruction matches discovered by tools/match_norm.py
_trans = DATA / 'build/transitive_map.json'
if _trans.exists():
    for k, v in json.loads(_trans.read_text()).items():
        p = v.get('plus_via_map')
        if p and p != '0x0':
            MANUAL[int(k, 16)] = int(p, 16)

_all = DATA / 'build/unmapped_all.json'
if _all.exists():
    for k, v in json.loads(_all.read_text()).items():
        for n in ('16', '12'):
            hits = v.get(n, [])
            if len(hits) == 1:
                MANUAL[int(k, 16)] = int(hits[0], 16)
                break

_matches = DATA / 'build/unmapped_matches.json'
if _matches.exists():
    for k, v in json.loads(_matches.read_text()).items():
        if len(v) == 1:
            MANUAL[int(k, 16)] = int(v[0], 16)

_mm = DATA / 'build/masked_map.json'
if _mm.exists():
    for k, v in json.loads(_mm.read_text()).items():
        if v.get('plus_n') == 1:
            MANUAL[int(k, 16)] = int(v['plus'][0], 16)

_ua = DATA / 'build/unmapped_all2.json'
if _ua.exists():
    for k, v in json.loads(_ua.read_text()).items():
        if v.get('plus_n') == 1:
            MANUAL[int(k, 16)] = int(v['plus'][0], 16)

_n6 = DATA / 'build/n6_map.json'
if _n6.exists():
    for k, v in json.loads(_n6.read_text()).items():
        if v.get('plus_n') == 1:
            MANUAL[int(k, 16)] = int(v['plus'][0], 16)

_exec = DATA / 'reports/insn_equiv_fast.json'
if _exec.exists():
    for k, v in json.loads(_exec.read_text()).items():
        if v.get('plus_n') == 1 and int(k, 16) not in (0x21802, 0x2B276):
            MANUAL[int(k, 16)] = int(v['plus'][0], 16)

_closure = DATA / 'reports/closure_map.json'
if _closure.exists():
    for k, v in json.loads(_closure.read_text()).items():
        if len(v.get('plus', [])) == 1:
            MANUAL[int(k, 16)] = int(v['plus'][0], 16)

_extra = HERE / 'build/extra_maps.json'
if _extra.exists():
    for k, v in json.loads(_extra.read_text()).items():
        MANUAL.setdefault(int(k, 16), int(v['target'], 16))

addr, payload, place = {}, bytearray(), []
for name, src, length in SEGMENTS:
    addr[name] = BASE + len(payload)
    place.append([name, src, length, addr[name]])
    payload += S[src:src + length]
code_names = {p[0] for p in place if not p[0].startswith('tab_')}


def relocate(x):
    for name, src, L, target in place:
        if src <= x < src + L:
            return target + (x - src)
    return None


def extent(x, limit=3000):
    p, n = x, 0
    while p < len(S) - 2 and n < limit:
        i = nxu16.decode(S, p); n += 1; p += i.size
        if i.mnemonic in ('RT', 'POP PC'):
            break
    return p - x


def pass_relocate():
    """Rewrite all branches/tables in the current payload; return unmapped set."""
    global payload, addr
    payload = bytearray()
    for p in place:
        p[3] = BASE + len(payload)
        addr[p[0]] = p[3]
        payload += S[p[1]:p[1] + p[2]]
    unmapped, relocs = set(), []
    for name, src, length, target in place:
        if name not in code_names:
            continue
        off = target - BASE
        p = src
        while p < src + length:
            ins = nxu16.decode(S, p)
            new_pc = target + (p - src)
            dst = ins.target
            if dst is not None and ins.kind in ('call', 'jump', 'branch'):
                new = MANUAL.get(dst)
                why = 'mapped' if new is not None else 'internal'
                if new is None:
                    new = relocate(dst)
                if new is None:
                    # byte-exact prologue signature match in the target ROM
                    pat = S[dst:dst + 16]
                    hits, j = [], 0
                    while len(hits) < 8:
                        j = T.find(pat, j)
                        if j < 0 or j >= 0x80000:
                            break
                        hits.append(j); j += 1
                    if len(hits) == 1:
                        new = hits[0]; MANUAL[dst] = new; why = 'exact-prologue'
                    else:
                        new = dst; why = 'UNMAPPED'; unmapped.add(dst)
                o = off + (p - src)
                if ins.size == 4:  # absolute B / BL
                    link = ins.opcode & 1
                    w = 0xF000 | (((new >> 16) & 0xF) << 8) | link
                    payload[o] = w & 0xFF; payload[o + 1] = w >> 8
                    payload[o + 2] = new & 0xFF; payload[o + 3] = (new >> 8) & 0xFF
                else:  # relative conditional branch: recompute disp8
                    disp = ((new - (new_pc + 2)) >> 1) & 0xFF
                    payload[o] = disp; payload[o + 1] = (ins.opcode >> 8) & 0xFF
                relocs.append({'source_pc': hex(p), 'insn': ins.text,
                               'source_target': hex(dst), 'new_target': hex(new),
                               'why': why, 'segment': name})
            p += ins.size
    # key tables: segment-4 offsets -> relocated absolute addresses
    tables = {}
    for name in ('tab_38DC', 'tab_52AE'):
        pp = next(x for x in place if x[0] == name)
        off, length = pp[3] - BASE, pp[2]
        entries = []
        for j in range(0, length, 2):
            raw = payload[off + j] | (payload[off + j + 1] << 8)
            dst = 0x40000 | raw
            new = MANUAL.get(dst) or relocate(dst) or dst
            payload[off + j] = new & 0xFF
            payload[off + j + 1] = (new >> 8) & 0xFF
            entries.append({'source': hex(dst), 'target': hex(new)})
        tables[name] = {'addr': hex(TAB38 if name == 'tab_38DC' else TAB52), 'entries': entries}
    # displacement operands referencing the old tables
    disp_fixes = []
    for name, src, length, target in place:
        if name not in code_names:
            continue
        off = target - BASE
        for old, tab in ((0x38DC, 'tab_38DC'), (0x52AE, 'tab_52AE')):
            needle = bytes((0x08, 0xA0, old & 0xFF, old >> 8))
            pos = off
            while True:
                pos = payload.find(needle, pos, off + length)
                if pos < 0:
                    break
                newoff = (TAB38 if tab == 'tab_38DC' else TAB52) & 0xFFFF
                payload[pos + 2] = newoff & 0xFF
                payload[pos + 3] = newoff >> 8
                disp_fixes.append({'source_pc': hex(src + pos - off),
                                   'table': tab, 'new_operand': hex(newoff)})
                pos += 4
    return unmapped, relocs, tables, disp_fixes


unmapped, relocs, tables, disp_fixes = pass_relocate()

_TRAMP = BASE + len(payload)

_EPI = _TRAMP + 22
MANUAL[0x86A4] = _EPI
unmapped, relocs, tables, disp_fixes = pass_relocate()
_BBF8 = addr['h_BBF8']
payload += bytes((0x00, 0x00, 0x11, 0x90, 0x37, 0xF0,
                  0x01, 0xF6, _BBF8 & 0xFF, (_BBF8 >> 8) & 0xFF,
                  0x01, 0xF6, 0x00, 0x00,
                  0x01, 0xF5, 0x00, 0xD0,
                  0x00, 0xF6, _TRAMP & 0xFF, (_TRAMP >> 8) & 0xFF))
payload += bytes((0xEA, 0xA1, 0x2E, 0xF4, 0x3E, 0xF8,
                  0x00, 0xF6, _TRAMP & 0xFF, (_TRAMP >> 8) & 0xFF))
# Loop trampoline and LEAVE replacement appended after the literal code.
# The source mode handler is one-shot; FY-523A invokes an out-of-range mode
# entry only once, so the trampoline calls it repeatedly.  LEAVE (0x86A4) is
# redirected to an epilogue that undoes ENTER and returns to the trampoline.


# FY-523A mode-id translation: the copied helper 0x424B0 compares the mode id
# against 0x0E; our installed mode id is 0xE1 (out of the firmware jump-table
# range, as required for the dispatcher to receive the mode id in R0).
_SRC_MODE_CMP = 0x424B6
for _name, _src, _L, _target in place:
    if _src <= _SRC_MODE_CMP < _src + _L:
        _o = _target - BASE + (_SRC_MODE_CMP - _src)
        assert payload[_o] == 0x0E and payload[_o + 1] == 0x70, payload[_o:_o + 2].hex()
        payload[_o] = 0xE1
        report_extra = {'source_pc': hex(_SRC_MODE_CMP), 'old': '0x0E', 'new': '0xE1'}
        break
else:
    pass  # helper mapped to factory code; no copied site to patch

# Tables live in bank-0 physical space so DSR=0 data accesses work while
# RAM writes (SB2 at 0xCA54) are not redirected to ROM.
_t38 = next(x for x in place if x[0] == 'tab_38DC')
_t52 = next(x for x in place if x[0] == 'tab_52AE')
(HERE / 'build/tables_at_fc00.bin').write_bytes(
    payload[_t38[3] - BASE:_t38[3] - BASE + _t38[2]] +
    payload[_t52[3] - BASE:_t52[3] - BASE + _t52[2]])
(HERE / 'build/literal_payload.bin').write_bytes(payload)
report = {
    'source_rom': str(HERE / 'rom/92b-original.bin'),
    'source_sha256': hashlib.sha256(S).hexdigest(),
    'target_rom': str(HERE / 'rom/880plus-original.bin'),
    'target_sha256': hashlib.sha256(T).hexdigest(),
    'base': hex(BASE), 'entry': hex(addr['core']),
    'trampoline': hex(_TRAMP), 'leave_epilogue': hex(_EPI),
    'segments': [{'name': n, 'source': hex(src), 'length': hex(L),
                  'target': hex(t)} for n, src, L, t in place],
    'branch_relocations': relocs,
    'table_relocations': tables,
    'displacement_fixes': disp_fixes,
    'helper_map': {hex(k): hex(v) for k, v in MANUAL.items()},
    'unmapped': sorted(hex(x) for x in unmapped),
    'payload_sha256': hashlib.sha256(payload).hexdigest(),
}
(HERE / 'build/literal_relocations.json').write_text(json.dumps(report, indent=2) + '\n')
print('MANUAL 0x11b76', hex(MANUAL.get(0x11B76,0)), 'in place', any(0x11B76==q[1] for q in place))
print('payload', len(payload), 'relocs', len(relocs), 'segments', len(place),
      'unmapped', len(unmapped))
for x in sorted(unmapped):
    print('  UNMAPPED', hex(x))
