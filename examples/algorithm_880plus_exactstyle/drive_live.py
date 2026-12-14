#!/usr/bin/env python3
"""Headless live verification of the exact-style Algorithm cwapp on FY-523A."""
import json
import subprocess
import time
from pathlib import Path

SCRATCH = Path('/Volumes/System (USB)/tmp/algo880plus_exactstyle')
MODEL = SCRATCH / 'live/model'
EVID = SCRATCH / 'live/evidence'
EVID.mkdir(parents=True, exist_ok=True)
CTL = '/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl'
EMU = '/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app/Contents/MacOS/CasioEmuMsvc'


def run(*a, timeout=10):
    try:
        return subprocess.run([str(x) for x in a], text=True,
                              capture_output=True, timeout=timeout).stdout.strip()
    except Exception:
        return ''


# Kill only our own sessions.
sessions = json.loads(run(CTL, 'sessions', '--json') or '{"sessions":[]}')
for s in sessions.get('sessions', []):
    if 'algo880plus_exactstyle' in s.get('model_path', ''):
        subprocess.run(['kill', str(s['pid'])])
time.sleep(1)
(MODEL / 'ram.dmp').unlink(missing_ok=True)
log = open(EVID / 'drive.log', 'w')
p = subprocess.Popen([EMU, f'model={MODEL}', 'headless=1'],
                     stdout=log, stderr=subprocess.STDOUT)
pid = None
for _ in range(60):
    try:
        ss = json.loads(run(CTL, 'sessions', '--json'))
    except Exception:
        ss = {'sessions': []}
    for s in ss.get('sessions', []):
        if str(s['model_path']) == str(MODEL) and s['reachable']:
            pid = s['pid']
            break
    if pid:
        break
    time.sleep(0.25)
assert pid, 'emulator did not start'


def ctl(*a):
    return run(CTL, '-s', pid, *a)


def shot(n):
    ctl('screenshot', EVID / f'{n}.png')


def key(k, ms=140):
    ctl('key', 'hold', k, str(ms))
    time.sleep(0.35)


def tap(k, ms=120):
    ctl('key', 'press', k)
    time.sleep(0.2)
    ctl('key', 'releaseall')
    time.sleep(0.25)


steps = {}
steps['boot'] = ctl('status')
shot('00_boot')
for i in range(3):
    key('PageDown')
steps['menu'] = ctl('status')
shot('01_menu')
tap('Return')
time.sleep(0.6)
steps['launched'] = ctl('status')
shot('02_prompt')
steps['state_prompt'] = ctl('read', '0xc6d0', '16')

# first key after launch is swallowed by the guard
key('P')          # swallowed
key('P')          # TOOLS
steps['tools'] = ctl('status')
shot('03_tools')
steps['state_tools'] = ctl('read', '0xc6d0', '16')

# choose Move (row 0) with EXE
tap('Return')
steps['arg_empty'] = ctl('status')
shot('04_arg_empty')
steps['state_arg_empty'] = ctl('read', '0xc6d0', '16')

tap('Keypad 5')
steps['arg_5'] = ctl('status')
shot('05_arg_5')
steps['state_arg_5'] = ctl('read', '0xc6d0', '16')

tap('Return')     # highlight Confirm
steps['arg_confirm'] = ctl('status')
shot('06_arg_confirm')
tap('Return')     # commit -> editor
steps['editor'] = ctl('status')
shot('07_editor')
steps['state_editor'] = ctl('read', '0xc6d0', '16')

# add Turn 90 via TOOLS -> Down -> Turn -> 90 -> confirm -> commit
key('P')
steps['tools2'] = ctl('status')
shot('08_tools2')
tap('Down')       # select Turn (row 1)
shot('08b_turn_selected')
tap('Return')
steps['turn_arg'] = ctl('status')
shot('08c_turn_arg')
tap('Keypad 9')
tap('Keypad 0')
shot('08d_turn_90')
tap('Return')
tap('Return')
steps['editor2'] = ctl('status')
shot('09_editor2')
steps['state_editor2'] = ctl('read', '0xc6d0', '16')

# run
tap('Return')
steps['run'] = ctl('status')
shot('10_run')
steps['state_run'] = ctl('read', '0xc6d0', '16')

# any key -> editor, then HOME exits
tap('Escape')
steps['back_editor'] = ctl('status')
shot('11_back_editor')
tap('Home')
time.sleep(0.5)
steps['home'] = ctl('status')
shot('12_home')

(EVID / 'drive_result.json').write_text(
    json.dumps({'pid': pid, 'steps': steps}, indent=2) + '\n')
print(json.dumps({
    'pid': pid,
    'launched': steps['launched'].splitlines()[:6],
    'state_prompt': steps['state_prompt'],
    'state_tools': steps['state_tools'],
    'state_arg_5': steps['state_arg_5'],
    'state_editor': steps['state_editor'],
    'state_run': steps['state_run'],
    'home': steps['home'].splitlines()[:6],
}, indent=2))
