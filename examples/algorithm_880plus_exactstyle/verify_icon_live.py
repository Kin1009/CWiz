#!/usr/bin/env python3
"""Capture the native menu page 2 and compare the ALGORITHM icon with 92B.

Drives a fresh headless session from the finalized ROM, pages to the second
menu screen, de-selects ALGORITHM (so its icon is drawn un-inverted exactly as
in the 92B reference), and compares the 64x16 icon rectangle pixel by pixel.
"""
import json
import subprocess
import time
from pathlib import Path
from PIL import Image

SCRATCH = Path('/Volumes/System (USB)/tmp/algo880plus_exactstyle')
MODEL = SCRATCH / 'live/model'
EVID = SCRATCH / 'live/evidence'
CTL = '/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl'
EMU = '/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app/Contents/MacOS/CasioEmuMsvc'


def run(*a, timeout=10):
    try:
        return subprocess.run([str(x) for x in a], text=True,
                              capture_output=True, timeout=timeout).stdout.strip()
    except Exception:
        return ''


sessions = json.loads(run(CTL, 'sessions', '--json') or '{"sessions":[]}')
for s in sessions.get('sessions', []):
    if 'algo880plus_exactstyle/live/model' in s.get('model_path', ''):
        subprocess.run(['kill', str(s['pid'])])
time.sleep(1)
(MODEL / 'ram.dmp').unlink(missing_ok=True)
p = subprocess.Popen([EMU, f'model={MODEL}', 'headless=1'],
                     stdout=open(EVID / 'icon_drive.log', 'w'),
                     stderr=subprocess.STDOUT)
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
assert pid


def ctl(*a):
    return run(CTL, '-s', pid, *a)


for _ in range(4):
    ctl('key', 'hold', 'PageDown', '140')
    time.sleep(0.3)
ctl('key', 'releaseall')
time.sleep(0.3)
ctl('key', 'hold', 'Left', '140')
time.sleep(0.3)
ctl('key', 'releaseall')
time.sleep(0.4)
ctl('screenshot', EVID / '15_menu_icon.png')

a = Image.open('/Volumes/System (USB)/tmp/algo880plus/live92b/shots/03_pd2.png').convert('L')
b = Image.open(EVID / '15_menu_icon.png').convert('L')
# 64x16 icon cell at screenshot (45,128) on 92B; identical frame on 880PLUS.
diff = 0
for y in range(16):
    for x in range(64):
        av = a.getpixel((45 + x, 128 + y))
        bv = b.getpixel((45 + x, 128 + y))
        diff += (av < 140) != (bv < 140)
report = {'icon_box': [45, 128, 64, 16], 'differing_pixels': diff,
          'evidence': str(EVID / '15_menu_icon.png')}
(EVID / 'icon_result.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
