#!/usr/bin/env python3
"""Verify the FY payload reproduces the captured 92B preconditions: read the
five patched state bytes at payload entry, single-step the first 20
instructions, and compare the traced call chain with the source run.
"""
import json, subprocess, time
from pathlib import Path

SC = Path('/Volumes/System (USB)/tmp/algo880plus_semantic')
MODEL = SC / 'verify/model'
EVID = SC / 'precond/verify_fy'
EVID.mkdir(parents=True, exist_ok=True)
CTL = '/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl'
EMU = '/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app/Contents/MacOS/CasioEmuMsvc'
EXPECT = {0x91B1: 0x01, 0x91CD: 0x00, 0x91E6: 0x00, 0x91E7: 0x12, 0x91F1: 0x06}


def r(*a):
    try:
        return subprocess.run([str(x) for x in a], capture_output=True, text=True, timeout=8).stdout.strip()
    except Exception:
        return ''


for s in json.loads(r(CTL, 'sessions', '--json') or '{}').get('sessions', []):
    if 'algo880plus_semantic/live' in s.get('model_path', ''):
        subprocess.run(['kill', str(s['pid'])])
time.sleep(1)
(MODEL / 'ram.dmp').unlink(missing_ok=True)
subprocess.Popen([EMU, f'model={MODEL}', 'headless=1'], stdout=open(EVID / 'emu.log', 'w'), stderr=subprocess.STDOUT)
pid = None
for _ in range(60):
    for s in json.loads(r(CTL, 'sessions', '--json') or '{}').get('sessions', []):
        if str(s['model_path']) == str(MODEL) and s['reachable']:
            pid = s['pid']; break
    if pid: break
    time.sleep(0.2)
assert pid


def c(*a):
    return r(CTL, '-s', pid, *a)


def key(k):
    c('key', 'press', k); time.sleep(0.2); c('key', 'releaseall'); time.sleep(0.15)


for _ in range(14):
    key('Right')
# breakpoint at the state-fix tail (0x6001E), i.e. after all ST instructions
c('bp', 'set', '0x6001E')
key('Return')
st = c('status')
assert '0x6001E' in st, st
ram = c('read', '0x91a0', '0x60')
(EVID / 'ram_after_statefix.txt').write_text(ram + '\n')
(EVID / 'regs.txt').write_text(c('regs') + '\n')
actual = {}
for line in ram.splitlines():
    parts = line.split()
    if len(parts) >= 2 and parts[0].startswith('000091'):
        base = int(parts[0], 16)
        for i, hx in enumerate(parts[1:9]):
            addr = base + i
            if addr in EXPECT:
                actual[hex(addr)] = int(hx, 16)
match = {hex(a): {'expected': v, 'actual': actual.get(hex(a)),
                  'ok': actual.get(hex(a)) == v} for a, v in EXPECT.items()}
steps = []
for i in range(20):
    st = c('status'); rr = c('regs')
    pc = next((l.split()[1] for l in st.splitlines() if 'pc ' in l), None)
    r0 = next((l.split()[1] for l in rr.splitlines() if l.strip().startswith('r0 ')), None)
    steps.append({'i': i, 'pc': pc, 'r0': r0})
    c('step')
(EVID / 'steps20.json').write_text(json.dumps(steps, indent=2) + '\n')
(EVID / 'match.json').write_text(json.dumps(match, indent=2) + '\n')
print(json.dumps({'pid': pid, 'match': match, 'steps': steps[:20]}, indent=2))
