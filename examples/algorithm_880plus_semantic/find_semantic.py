#!/usr/bin/env python3
"""Find FY-523A factory routines semantically equivalent to fx-92B Algorithm
routines. Equivalence = same normalized instruction sequence (mnemonic,
condition, operand roles; register numbers and immediates masked).  This is
semantic equivalence, NOT byte equality: register reallocation and different
immediates are allowed and recorded.
"""
import json, re, sys
from pathlib import Path
sys.path.insert(0, '/Volumes/Code/Wiz/firmware-re/fx580/tools')
import nxu16

S = Path('/Volumes/System (USB)/tmp/algo880plus/rom/92b-original.bin').read_bytes()
T = Path('/Volumes/System (USB)/tmp/algo880plus/rom/880plus-original.bin').read_bytes()
A = Path('/Volumes/System (USB)/tmp/algo880plus/rom/880-original.bin').read_bytes()

REG = re.compile(r'\b(?:XR|QR|ER|R)\d+\b')
HEX = re.compile(r'\b0x[0-9A-Fa-f]+\b')
IMM = re.compile(r'#[0-9A-Fa-f]+H')
DISP = re.compile(r'\b[0-9A-Fa-f]{1,4}H\b')


def norm(ins):
    t = ins.text.strip()
    t = HEX.sub('#', t)
    t = REG.sub('REG', t)
    t = IMM.sub('#', t)
    t = DISP.sub('#', t)
    # keep mnemonic + condition as the identity anchor
    return ins.mnemonic + ' ' + t


def func_tokens(rom, start, maxn=2000):
    p, out = start, []
    for _ in range(maxn):
        if p >= len(rom) - 2:
            break
        ins = nxu16.decode(rom, p)
        out.append((p, ins, norm(ins)))
        if ins.mnemonic in ('RT', 'POP PC', 'BRK'):
            break
        p = ins.next_addr
    return out


def linear_tokens(rom):
    toks, starts, p = [], [], 0
    while p < len(rom) - 2:
        ins = nxu16.decode(rom, p)
        toks.append(norm(ins))
        starts.append(p)
        np = ins.next_addr
        p = np if np > p else p + 2
    return toks, starts


def find(want, ttoks, tstarts, limit=40):
    """want = list of normalized tokens. Find windows in target."""
    n = len(want)
    hits = []
    if n == 0 or n > len(ttoks):
        return hits
    for i in range(len(ttoks) - n + 1):
        if ttoks[i] == want[0] and ttoks[i:i + n] == want:
            hits.append(tstarts[i])
            if len(hits) >= limit:
                break
    return hits


def main():
    Tt, Ts = linear_tokens(T)
    At, As = linear_tokens(A)
    sources = {
        'core_42CDE': 0x42CDE,
        'h_BBF8': 0x0BBF8,
        'h_21802': 0x21802,
        'h_BC56': 0x0BC56,
        'h_BCB2': 0x0BCB2,
    }
    if len(sys.argv) > 1:
        sources = {f'arg_{sys.argv[1]}': int(sys.argv[1], 16)}
    out = {}
    for name, a in sources.items():
        ft = func_tokens(S, a)
        want = [x[2] for x in ft]
        print(f'== {name} @ 0x{a:X}: {len(want)} insns, ends 0x{ft[-1][0]:X} ({ft[-1][1].text})')
        hp = find(want, Tt, Ts)
        ha = find(want, At, As)
        print(f'   PLUS full-seq hits: {[hex(x) for x in hp[:20]]}')
        print(f'   880 full-seq hits: {[hex(x) for x in ha[:20]]}')
        out[name] = {'src': hex(a), 'len': len(want),
                     'plus': [hex(x) for x in hp], 'a880': [hex(x) for x in ha]}
    Path('/Volumes/System (USB)/tmp/algo880plus_semantic/semantic_full.json').write_text(
        json.dumps(out, indent=2) + '\n')


if __name__ == '__main__':
    main()
