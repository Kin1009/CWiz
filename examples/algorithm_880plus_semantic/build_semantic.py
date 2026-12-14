#!/usr/bin/env python3
"""Build the semantic-equivalence Algorithm payload for FY-523A.

The payload contains only calls to FY-523A *factory* routines that were proven
semantically equivalent to the fx-92B Algorithm routines (see the mapping doc).
No fx-92B instruction bytes are copied when a factory equivalent exists.
"""
import json
from pathlib import Path

HERE = Path('/Volumes/Code/Wiz/examples/algorithm_880plus_semantic')
BASE = 0x60000

# FY-523A factory entry points (addresses re-derived from the stock ROM).
# 0xD1F8 is the normalized-instruction equivalent of 92B 0xBCB2;
# 0x3DD52 is the factory key-input helper (equivalent to 92B 0x34FC8/0x9630).
FACTORY = {
    'opt_handler_equiv_BCB2': 0x0D1F8,
    'key_input_equiv_9630': 0x03DD52,
    'leave': 0x09A76,
}


def b_bl(addr):
    """Assemble an absolute BL (4 bytes)."""
    w = 0xF000 | (((addr >> 16) & 0xF) << 8) | 1
    return bytes((w & 0xFF, w >> 8, addr & 0xFF, (addr >> 8) & 0xFF))


def b_b(addr):
    w = 0xF000 | (((addr >> 16) & 0xF) << 8)
    return bytes((w & 0xFF, w >> 8, addr & 0xFF, (addr >> 8) & 0xFF))


# FY state bytes that differ from the captured 92B precondition at the
# Algorithm handler entry (see precond/92b/ram_at_bp.txt vs precond/fy_v2/entry.txt).
# Each pair is MOV R0,#imm ; ST R0,0x91xx  (6 bytes).
STATE_FIX = [
    (0x91B1, 0x01),   # 92B 0x01, FY 0x00
    (0x91CD, 0x00),   # 92B 0x00, FY 0x01
    (0x91E6, 0x00),   # 92B 0x00, FY 0x0B
    (0x91E7, 0x12),   # 92B 0x12, FY 0x12 (unchanged, kept for completeness)
    (0x91F1, 0x06),   # 92B 0x06, FY 0x0E
    (0x9208, 0x01),   # pending-key flag: 0x346BA returns key 0xFC24 when 1
]
# Word store: the 92B Algorithm idle state byte 0x919E = 0xFC26
# (captured live at the 0x2B276 key-loop breakpoint with R0=0).
WORD_FIX = [(0x919E, 0xFC26)]


def state_fix_bytes():
    out = bytearray()
    for addr, val in STATE_FIX:
        out += bytes((val, 0x00, 0x11, 0x90, addr & 0xFF, addr >> 8))
    for addr, val in WORD_FIX:
        # MOV R0,#lo ; MOV R1,#hi ; ST ER0,addr
        out += bytes((val & 0xFF, 0x00, (val >> 8) & 0xFF, 0x01,
                      0x11, 0x90, addr & 0xFF, addr >> 8))
    return out


def build():
    p = bytearray()
    # Full prologue at 0x60000: source state bytes + key buffer + flag re-arm.
    p += state_fix_bytes()
    p += b_bl(FACTORY['opt_handler_equiv_BCB2'])
    # Loop back to the FULL prologue so every iteration re-establishes all
    # state (including the one-shot 0x9208 flag and the 0x919E idle value).
    p += b_b(BASE)
    out = HERE / 'build' / 'semantic_payload.bin'
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(p)
    report = {
        'base': hex(BASE),
        'entry': hex(BASE),
        'length': len(p),
        'factory_routines': {k: hex(v) for k, v in FACTORY.items()},
        'sha256': __import__('hashlib').sha256(p).hexdigest(),
    }
    (HERE / 'build' / 'semantic_payload.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    build()
