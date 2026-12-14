#!/usr/bin/env python3
"""Find the exact 2-plane encoding of the fx-92B Algorithm menu icon.

The firmware maps each (plane1,plane2) pair to one of four greys.  We derive
the icon bitmap from the original screenshot and try all shade->plane-pair
permutations and both bit orders, rendering each candidate on the 880PLUS
until the screenshot icon matches the source pixel for pixel.
"""
import itertools
import json
import subprocess
import time
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
TMP = Path('/tmp/icon_solve')
TMP.mkdir(exist_ok=True)
SRC = Image.open('/Volumes/System (USB)/tmp/algo880plus/live92b/shots/03_pd2.png').convert('L')
CTL = '/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl'
EMU = '/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app/Contents/MacOS/CasioEmuMsvc'
ROMS = [(HERE / 'build/algorithm_cwapp.bin').read_bytes(),
        (HERE / 'build/algorithm_final.bin').read_bytes()]
MODEL = Path('/Volumes/System (USB)/tmp/algo880plus_exactstyle/live/model')

SHADES = {170: 'bg', 73: 'gray', 25: 'dark', 223: 'light'}
PAIRS = [(0, 0), (1, 0), (0, 1), (1, 1)]


def run(*a, timeout=10):
    try:
        return subprocess.run([str(x) for x in a], text=True,
                              capture_output=True, timeout=timeout).stdout.strip()
    except Exception:
        return ''


def kill_ours():
    ss = json.loads(run(CTL, 'sessions', '--json') or '{"sessions":[]}')
    for s in ss.get('sessions', []):
        if ('algo880plus_exactstyle' in s.get('model_path', '') or
                '/tmp/icon_solve' in s.get('model_path', '')):
            subprocess.run(['kill', str(s['pid'])])


def render(pairmap, msbit):
    p1, p2 = bytearray(0x80), bytearray(0x80)
    for y in range(16):
        for x in range(64):
            shade = SHADES.get(SRC.getpixel((45 + x, 128 + y)), 'bg')
            a, b = pairmap[shade]
            bit = (0x80 >> (x % 8)) if msbit else (1 << (x % 8))
            if a:
                p1[y * 8 + x // 8] |= bit
            if b:
                p2[y * 8 + x // 8] |= bit
    return bytes(p1) + bytes(p2)


def test(icon, idx):
    kill_ours()
    time.sleep(0.6)
    rom = bytearray(ROMS[0])
    rom[0x5C812:0x5C912] = icon
    mp = TMP / f'm{idx}'
    if mp.exists():
        import shutil
        shutil.rmtree(mp)
    mp.mkdir(parents=True)
    for f in (MODEL.glob('*')):
        if f.name != 'rom.bin':
            subprocess.run(['cp', '-R', str(f), str(mp / f.name)])
    (mp / 'rom.bin').write_bytes(rom)
    p = subprocess.Popen([EMU, f'model={mp}', 'headless=1'],
                         stdout=open(TMP / f'emu{idx}.log', 'w'),
                         stderr=subprocess.STDOUT)
    pid = None
    for _ in range(60):
        ss = json.loads(run(CTL, 'sessions', '--json') or '{"sessions":[]}')
        for s in ss.get('sessions', []):
            if str(s['model_path']) == str(mp) and s['reachable']:
                pid = s['pid']
                break
        if pid:
            break
        time.sleep(0.2)
    if not pid:
        return 9999
    for _ in range(4):
        run(CTL, '-s', pid, 'key', 'hold', 'PageDown', '120')
        time.sleep(0.22)
    run(CTL, '-s', pid, 'key', 'releaseall')
    time.sleep(0.2)
    run(CTL, '-s', pid, 'key', 'hold', 'Left', '120')
    time.sleep(0.22)
    run(CTL, '-s', pid, 'key', 'releaseall')
    time.sleep(0.3)
    shot = TMP / f'shot{idx}.png'
    run(CTL, '-s', pid, 'screenshot', shot)
    subprocess.run(['kill', str(pid)])
    b = Image.open(shot).convert('L')
    d = 0
    for y in range(16):
        for x in range(64):
            av = SRC.getpixel((45 + x, 128 + y)) < 140
            bv = b.getpixel((45 + x, 128 + y)) < 140
            d += av != bv
    return d


def main():
    results = []
    idx = 0
    for msbit in [True, False]:
        for perm in itertools.permutations(PAIRS):
            m = dict(zip(['bg', 'gray', 'dark', 'light'], perm))
            icon = render(m, msbit)
            d = test(icon, idx)
            results.append((d, msbit, m, idx))
            print(idx, 'msbit', msbit, 'diff', d, m, flush=True)
            idx += 1
    results.sort(key=lambda r: (r[0], r[1]))
    best = results[0]
    print('BEST', best)
    icon = render(best[2], best[1])
    (HERE / 'icon_planes.bin').write_bytes(icon)
    (HERE / 'build/icon_encoding.json').write_text(json.dumps({
        'diff': best[0], 'msbit': best[1],
        'mapping': {k: list(v) for k, v in best[2].items()},
        'sha256': __import__('hashlib').sha256(icon).hexdigest(),
    }, indent=2) + '\n')


if __name__ == '__main__':
    main()
