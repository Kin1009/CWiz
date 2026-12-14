#!/usr/bin/env python3
"""Finalize the literal-copy payload: redirect blocking getkey calls to the
documented RAM-fed shim, prepend the 6+ reproduced state bytes, append the
shim and loop trampoline.  All changes are documented instruction-by-
instruction in the mapping report.
"""
import hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = 0x60000
GETKEY = 0x29958
# Free space after the literal payload (payload ends ~0x6F01E); segment 6 ends
# at 0x70000, leaving >0xFF0 bytes for prologue/shim/loop.
STATE = 0x6F020   # 6 byte fixes + word fix + BL + B
SHIM = 0x6F060
LOOP = 0x6F070

STATE_FIX = [(0x91B1, 0x01), (0x91CD, 0x00), (0x91E6, 0x00),
             (0x91E7, 0x12), (0x91F1, 0x06), (0x9208, 0x01)]
WORD_FIX = [(0x919E, 0xFC26)]


def b_bl(addr):
    w = 0xF000 | (((addr >> 16) & 0xF) << 8) | 1
    return bytes((w & 0xFF, w >> 8, addr & 0xFF, (addr >> 8) & 0xFF))


def b_b(addr):
    w = 0xF000 | (((addr >> 16) & 0xF) << 8)
    return bytes((w & 0xFF, w >> 8, addr & 0xFF, (addr >> 8) & 0xFF))


def main():
    payload = bytearray((HERE / 'build/literal_payload.bin').read_bytes())
    if len(payload) < LOOP - BASE + 8:
        payload.extend(bytes(LOOP - BASE + 8 - len(payload)))
    j = json.loads((HERE / 'build/literal_relocations.json').read_text())
    segs = {s['name']: s for s in j['segments']}
    patches = []
    for r in j['branch_relocations']:
        if r.get('new_target') != hex(GETKEY) or r.get('insn', '').split()[0] != 'BL':
            continue
        seg = segs.get(r['segment'])
        if not seg:
            continue
        src = int(seg['source'], 16); tgt = int(seg['target'], 16)
        off = (tgt - BASE) + (int(r['source_pc'], 16) - src)
        if off + 4 > len(payload) or (payload[off + 1] & 0xF0) != 0xF0:
            continue
        payload[off:off + 4] = b_bl(SHIM)
        patches.append({'source_pc': r['source_pc'], 'payload_off': hex(off),
                        'from': hex(GETKEY), 'to': hex(SHIM)})

    # Prologue: reproduce source state bytes on entry.
    pre = bytearray()
    for a, v in STATE_FIX:
        pre += bytes((v, 0x00, 0x11, 0x90, a & 0xFF, a >> 8))
    for a, v in WORD_FIX:
        pre += bytes((v & 0xFF, 0x00, (v >> 8) & 0xFF, 0x01,
                      0x11, 0x90, a & 0xFF, a >> 8))
    assert STATE + len(pre) + 8 <= SHIM
    payload[STATE - BASE:STATE - BASE + len(pre)] = pre
    payload[STATE - BASE + len(pre):STATE - BASE + len(pre) + 4] = b_bl(BASE)
    payload[STATE - BASE + len(pre) + 4:STATE - BASE + len(pre) + 8] = b_b(STATE)
    # Shim: L ER0,0x91FE ; RT  (host-written key code)
    payload[SHIM - BASE:SHIM - BASE + 6] = bytes((0x10, 0x90, 0xFE, 0x91, 0x1F, 0xFE))
    # Loop re-enters the full prologue each iteration (re-arms 0x9208).
    payload[LOOP - BASE:LOOP - BASE + 8] = b_b(STATE)
    out = HERE / 'build/literal_final.bin'
    out.write_bytes(payload)
    rep = {'base': hex(BASE), 'dispatch_entry': hex(STATE), 'shim': hex(SHIM),
           'key_ram': '0x91FE', 'getkey_redirects': patches,
           'state_bytes': [hex(a) for a, _ in STATE_FIX],
           'word_fix': {hex(a): hex(v) for a, v in WORD_FIX},
           'length': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}
    (HERE / 'build/literal_final.json').write_text(json.dumps(rep, indent=2) + '\n')
    print(json.dumps({k: v for k, v in rep.items() if k != 'getkey_redirects'}, indent=2))
    print('getkey redirects:', len(patches))


if __name__ == '__main__':
    main()
