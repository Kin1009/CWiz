#!/usr/bin/env python3
"""Independently verify the semantic (normalized-instruction) mapping table.

For each 92B source address -> FY-523A target address, decode the function
body in both ROMs with the canonical nxu16 decoder and compare the normalized
instruction sequence (mnemonic + operand roles; register numbers and numeric
immediates masked).  A match is *semantic equivalence*, not byte equality.
"""
import json, random, re, sys
from pathlib import Path
sys.path.insert(0, '/Volumes/Code/Wiz/firmware-re/fx580/tools')
import nxu16

S = Path('/Volumes/System (USB)/tmp/algo880plus/rom/92b-original.bin').read_bytes()
T = Path('/Volumes/System (USB)/tmp/algo880plus/rom/880plus-original.bin').read_bytes()
REG = re.compile(r'\b(?:XR|QR|ER|R)\d+\b')
HEX = re.compile(r'\b0x[0-9A-Fa-f]+\b')
IMM = re.compile(r'#[0-9A-Fa-f]+H')
DISP = re.compile(r'\b[0-9A-Fa-f]{1,4}H\b')


def norm(i):
    t = i.text.strip()
    t = HEX.sub('#', t); t = REG.sub('REG', t)
    t = IMM.sub('#', t); t = DISP.sub('#', t)
    return i.mnemonic + ' ' + t


def seq(rom, a, maxn=300):
    p, out = a, []
    for _ in range(maxn):
        i = nxu16.decode(rom, p)
        out.append(norm(i))
        if i.mnemonic in ('RT', 'POP PC', 'BRK'):
            break
        np = i.next_addr
        p = np if np > p else p + 2
    return out


MAP = json.loads(Path('/Volumes/System (USB)/tmp/algo880plus/build/literal_relocations.json').read_text())['helper_map']
items = [(int(k, 16), int(v, 16)) for k, v in MAP.items() if v and v != '0x0']
random.seed(523)
sample = random.sample(items, min(40, len(items)))
ok = 0
rows = []
for s, t in sample:
    a, b = seq(S, s), seq(T, t)
    same = a == b
    ok += same
    rows.append({'src': hex(s), 'dst': hex(t), 'len': len(a), 'equal': same})
out = {'total_mappings': len(items), 'sampled': len(sample), 'verified_equal': ok, 'rows': rows}
Path('build/mapping_verification.json').write_text(json.dumps(out, indent=2) + '\n')
print(json.dumps({'total_mappings': len(items), 'sampled': len(sample), 'verified_equal': ok}, indent=2))
