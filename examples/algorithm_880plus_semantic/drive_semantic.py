#!/usr/bin/env python3
"""Headless live verification of the semantic-equivalence Algorithm mode."""
import json, subprocess, time
from pathlib import Path

SC = Path('/Volumes/System (USB)/tmp/algo880plus_semantic')
MODEL = SC / 'live/model'
EVID = SC / 'live/evidence'
EVID.mkdir(parents=True, exist_ok=True)
CTL = '/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl'
EMU = '/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app/Contents/MacOS/CasioEmuMsvc'


def run(*a, timeout=10):
    try:
        return subprocess.run([str(x) for x in a], text=True, capture_output=True, timeout=timeout).stdout.strip()
    except Exception:
        return ''


sessions = json.loads(run(CTL, 'sessions', '--json') or '{"sessions":[]}')
for s in sessions.get('sessions', []):
    if 'algo880plus_semantic/live' in s.get('model_path', ''):
        subprocess.run(['kill', str(s['pid'])])
time.sleep(1)
(MODEL / 'ram.dmp').unlink(missing_ok=True)
log = open(EVID / 'drive.log', 'w')
p = subprocess.Popen([EMU, f'model={MODEL}', 'headless=1'], stdout=log, stderr=subprocess.STDOUT)
pid = None
for _ in range(60):
    ss = json.loads(run(CTL, 'sessions', '--json') or '{"sessions":[]}')
    for s in ss.get('sessions', []):
        if str(s['model_path']) == str(MODEL) and s['reachable']:
            pid = s['pid']
            break
    if pid:
        break
    time.sleep(0.25)
assert pid, 'emulator session unreachable'


def ctl(*a):
    return run(CTL, '-s', pid, *a)


def shot(n):
    ctl('screenshot', EVID / f'{n}.png')


def key(k, ms=150):
    ctl('key', 'press', k)
    time.sleep(0.25)
    ctl('key', 'releaseall')
    time.sleep(0.2)


steps = {}
steps['boot'] = ctl('status')
shot('v00_boot')
# Selection order (verified live): Calculate, Statistics, Distribution,
# Spreadsheet, Table, Equation, Inequality, Complex, Base-N, Matrix, Vector,
# Ratio, Math Box, MathExplorer, ALGORITHM  ->  14 Right presses.
for _ in range(14):
    key('Right')
steps['menu'] = ctl('status')
shot('v01_menu')
ctl('bp', 'set', '0x60000')
ctl('key', 'press', 'Return')
time.sleep(0.8)
ctl('key', 'releaseall')
time.sleep(0.8)
steps['launched'] = ctl('status')
steps['bp_hits'] = ctl('bp', 'hits', '0x60000')
shot('v02_launched')
ctl('bp', 'clearall')
ctl('resume')
time.sleep(0.4)
key('P')
key('P')
steps['tools'] = ctl('status')
shot('v03_tools')
key('Keypad 1')
steps['arg'] = ctl('status')
shot('v04_arg')
ctl('key', 'press', 'Keypad 5')
time.sleep(0.2)
ctl('key', 'releaseall')
time.sleep(0.3)
ctl('key', 'press', 'Return')
time.sleep(0.3)
ctl('key', 'releaseall')
time.sleep(0.4)
steps['commit'] = ctl('status')
shot('v05_commit')
(EVID / 'drive_result.json').write_text(json.dumps({'pid': pid, 'steps': steps}, indent=2) + '\n')
print(json.dumps({'pid': pid,
                  'bp_hits': steps['bp_hits'],
                  'launched_pc': [x for x in steps['launched'].splitlines() if 'pc ' in x],
                  'tools_pc': [x for x in steps['tools'].splitlines() if 'pc ' in x]}, indent=2))
