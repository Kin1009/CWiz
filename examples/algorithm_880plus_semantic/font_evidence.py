#!/usr/bin/env python3
"""Record authoritative two-level font-table facts relevant to visual fidelity.

Source: https://h.20142022.xyz/2-level-font/ (extracted JSON supplied by user)
File:   /Volumes/System (USB)/tmp/font_map_2level.json

FY = ClassWiz CW PLUS (fx-880BTG PLUS / FY-523A target)
EY = ClassWiz CW (fx-92B Secondaire is EY-class)
CY = ClassWiz X (fx-580VN X bridge reference)
"""
import json
from pathlib import Path

SRC = Path('/Volumes/System (USB)/tmp/font_map_2level.json')
OUT = Path('/Volumes/Code/Wiz/examples/algorithm_880plus_semantic/build/font_evidence.json')
j = json.loads(SRC.read_text())


def summary(model, table):
    d = j[model].get(table)
    if d is None:
        return None
    return {
        'count': d['count'], 'width': d['width'], 'height': d['height'],
        'code_start': hex(d['start']), 'code_end': hex(d['end']),
        'new_plus_codes': {k: v for k, v in d['inputMap'].items()
                           if int(k, 16) >= 0xF047 and v} if model == 'FY' else None,
    }


facts = {
    'source': 'https://h.20142022.xyz/2-level-font/',
    'models': {'FY': 'ClassWiz CW PLUS (FY-523A target)',
               'EY': 'ClassWiz CW (fx-92B source class)',
               'CY': 'ClassWiz X (bridge reference)'},
    'EY_VN_F4': summary('EY', 'VN_F4'),
    'CY_VN_F4': summary('CY', 'VN_F4'),
    'VN_F4_identical_EY_CY': j['EY']['VN_F4']['inputMap'] == j['CY']['VN_F4']['inputMap'],
    'FY_VN_F4_present': 'VN_F4' in j['FY'],
    'EY_UN_F0': summary('EY', 'UN_F0'),
    'FY_UN_F0': summary('FY', 'UN_F0'),
    'algorithm_ui_note': (
        "The original fx-92B Algorithm mode's icon (0x46974, 64x16 two-plane) and "
        'label (0x485C6, 64x13 1bpp) are copied byte-for-byte, so no F0/F4 font '
        'glyphs are needed to reproduce its visual style. No glyph substitution '
        'or new font table is introduced by this port.'),
}
OUT.parent.mkdir(exist_ok=True)
OUT.write_text(json.dumps(facts, indent=2, ensure_ascii=False) + '\n')
print(json.dumps({k: v for k, v in facts.items() if k != 'EY_UN_F0'}, indent=2, ensure_ascii=False)[:2500])
