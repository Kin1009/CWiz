#!/usr/bin/env python3
"""Build a semantic-equivalence payload with a documented call-boundary shim.

The FY-523A factory handler 0xD1F8 (provably equivalent to fx-92B 0xBCB2) is
relocated verbatim into segment 6.  Its single `BL 0x29958` (hardware getkey)
is replaced by `BL <shim>`; every other instruction is preserved.  Internal
branches are rebound to the relocated addresses; external BLs stay absolute.
The shim returns a key code from RAM (0x91FE low, 0x91FF high) so the host can
drive the handler deterministically without the hardware key matrix.

Instruction-level documentation of the shim:
    L ER0, 0x91FE   ; load the 16-bit key code prepared by the host
    RT              ; return to the BL caller (handler's R0/R1 = key code)
No source Algorithm routine is replaced; the shim only substitutes the
hardware-blocking callee at the call boundary.
"""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, '/Volumes/Code/Wiz/firmware-re/fx580/tools')
import nxu16

HERE = Path(__file__).resolve().parent
T = Path('/Volumes/System (USB)/tmp/algo880plus/rom/880plus-original.bin').read_bytes()
BASE = 0x60000
SRC, END = 0xD1F8, 0xD352
GETKEY = 0x29958
KEYRAM = 0x91FE
SHIM = 0x60400
LOOP = 0x60410


def b_bl(addr):
    w = 0xF000 | (((addr >> 16) & 0xF) << 8) | 1
    return bytes((w & 0xFF, w >> 8, addr & 0xFF, (addr >> 8) & 0xFF))


def b_b(addr):
    w = 0xF000 | (((addr >> 16) & 0xF) << 8)
    return bytes((w & 0xFF, w >> 8, addr & 0xFF, (addr >> 8) & 0xFF))


def relocate(dst, target):
    """Re-encode a 4-byte absolute B/BL to a new 20-bit target."""
    w = 0xF000 | (((target >> 16) & 0xF) << 8) | (1 if dst['link'] else 0)
    return bytes((w & 0xFF, w >> 8, target & 0xFF, (target >> 8) & 0xFF))


def build():
    payload = bytearray(0x410)
    relocs = []
    p = SRC
    while p < END:
        ins = nxu16.decode(T, p)
        off = p - SRC
        new = BASE + off
        data = T[p:p + ins.size]
        tg = ins.target
        if tg is not None and ins.kind in ('call', 'jump', 'branch'):
            d = {'link': bool(ins.opcode & 1)}
            if tg == GETKEY:
                # call-boundary substitution: documented shim, not a source routine
                nt = SHIM
                why = 'getkey->shim'
            elif SRC <= tg < END:
                nt = BASE + (tg - SRC)
                why = 'internal'
            else:
                nt = tg
                why = 'external-factory'
            if ins.size == 4:
                data = relocate(d, nt)
            relocs.append({'src_pc': hex(p), 'insn': ins.text,
                           'from': hex(tg), 'to': hex(nt), 'why': why})
        payload[off:off + ins.size] = data
        p = ins.next_addr

    # Shim at 0x60400: L ER0,0x91FE ; RT   (6 bytes, documented above)
    shim = bytes((0x10, 0x90, KEYRAM & 0xFF, KEYRAM >> 8, 0x1F, 0xFE))
    payload[SHIM - BASE:SHIM - BASE + 6] = shim
    # Loop: BL relocated handler ; B loop  (force mode re-entry each iteration)
    payload[LOOP - BASE:LOOP - BASE + 4] = b_bl(BASE)
    payload[LOOP - BASE + 4:LOOP - BASE + 8] = b_b(LOOP)

    out = HERE / 'build/shim_payload.bin'
    out.write_bytes(payload)
    rep = {
        'source': hex(SRC), 'source_end': hex(END), 'base': hex(BASE),
        'relocated_insns': len(relocs),
        'getkey_shim': hex(SHIM), 'key_ram': hex(KEYRAM),
        'dispatch_entry': hex(LOOP),
        'length': len(payload),
        'sha256': hashlib.sha256(payload).hexdigest(),
        'relocations': relocs,
    }
    (HERE / 'build/shim_payload.json').write_text(json.dumps(rep, indent=2) + '\n')
    print(json.dumps({k: v for k, v in rep.items() if k != 'relocations'}, indent=2))
    print('getkey redirects:', [r for r in relocs if r['why'] == 'getkey->shim'])


if __name__ == '__main__':
    build()
