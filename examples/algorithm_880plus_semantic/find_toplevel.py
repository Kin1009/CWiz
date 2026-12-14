#!/usr/bin/env python3
"""Search FY-523A for instruction-level equivalents of the 92B Algorithm
top-level handlers 0xBBF8 (mode entry) and 0x2B276 (key/render loop).
"""
import re, sys
from pathlib import Path
sys.path.insert(0, '/Volumes/Code/Wiz/firmware-re/fx580/tools')
import nxu16
S = Path('/Volumes/System (USB)/tmp/algo880plus/rom/92b-original.bin').read_bytes()
T = Path('/Volumes/System (USB)/tmp/algo880plus/rom/880plus-original.bin').read_bytes()
REG = re.compile(r'\b(?:XR|QR|ER|R)\d+\b'); HEX = re.compile(r'0x[0-9A-Fa-f]+')
IMM = re.compile(r'#[0-9A-Fa-f]+H'); D = re.compile(r'\b[0-9A-Fa-f]{2,4}H\b')


def norm(i):
    t = i.text.strip(); t = HEX.sub('#', t); t = REG.sub('REG', t)
    t = IMM.sub('#', t); t = D.sub('#', t)
    return i.mnemonic + ' ' + t


def arrange(rom):
    toks, starts, p = [], [], 0
    while p < len(rom) - 2:
        i = nxu16.decode(rom, p); toks.append(norm(i)); starts.append(p)
        np = i.next_addr; p = np if np > p else p + 2
    return toks, starts


St, Ss = arrange(S); Tt, Ts = arrange(T)
for name, addr, n in [('BBF8', 0xBBF8, 26), ('2B276', 0x2B276, 16), ('21802', 0x21802, 12)]:
    ix = Ss.index(addr)
    want = St[ix:ix + n]
    hits = []
    for j in range(len(Tt) - n + 1):
        if Tt[j] == want[0] and Tt[j:j + n] == want:
            hits.append(Ts[j])
    print(f'{name} n={n} FY hits: {[hex(h) for h in hits[:20]]}')
    # relaxed: first 8 tokens only
    w8 = want[:8]
    h8 = []
    for j in range(len(Tt) - 8 + 1):
        if Tt[j] == w8[0] and Tt[j:j + 8] == w8:
            h8.append(Ts[j])
    print(f'   first-8 hits: {[hex(h) for h in h8[:20]]}')
