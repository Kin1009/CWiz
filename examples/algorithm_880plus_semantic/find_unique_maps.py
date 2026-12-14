#!/usr/bin/env python3
"""Find FY factory routines matching unmapped 92B targets by a UNIQUE
normalized-instruction sequence of 24/20/16/12 tokens.  Produces extra_maps.json.
"""
import json, re, sys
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
j = json.loads((Path(__file__).resolve().parent / 'build/literal_relocations.json').read_text())
out = {}
for u in j['unmapped']:
    a = int(u, 16); ix = Ss.index(a)
    for n in (24, 20, 16, 12):
        w = St[ix:ix + n]
        hits = [Ts[k] for k in range(len(Tt) - n + 1) if Tt[k:k + n] == w]
        if len(hits) == 1:
            out[u] = {'target': hex(hits[0]), 'tokens': n,
                      'source_dis': [nxu16.decode(S, p).text for p in [a]],
                      'target_dis': [nxu16.decode(T, hits[0]).text]}
            break
Path(__file__).resolve().parent.joinpath('build/extra_maps.json').write_text(json.dumps(out, indent=2) + '\n')
print('unique maps', len(out), 'of', len(j['unmapped']))
