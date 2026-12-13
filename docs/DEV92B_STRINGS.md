# Extracting all strings from fx-92B Secondaire using the site's JS logic

Yes — `https://t.20142022.xyz/main.js` was fully analyzed earlier (see
`CWII_MENU_FONT_FROM_SITE.md`). This report applies its **Local Strings Editor**
algorithm to the stock EY‑007A 92B ROM.

## Ported algorithm (1:1 from main.js)

1. `loadCharacterMap()` — merge `inputMap` from `public_font_map_dist.json`,
   EY section: `UN_00`, `UN_F0`, `CN_F1`, `CN_F2`, `SR_F3`, `VN_F4` (975 keys).
2. `lookupLanguage()` — find signature
   `5e f8 5e f4 05 f8 10 90 bb 91 00 01 06 f0 85 f2 2b 93 2a 92 08 a0 ?? ?? 26 f0 08 a2 fc ff 08 90 fe ff 25 f4 00 82 45 f0 1e f4 1e f8 1f fe`,
   add `0x16` → word at that address is the language LUT.
   - Signature found at **`0x2B1B6`**; word at `0x2B1CC` is `D4 48`.
   - **Important correction:** the site's `lookupLanguage()` reads that word
     **big-endian** (`be_read`) → `0xD448`, which is wrong on this ROM. Reading
     **little-endian** yields **`0x48D4`**, which is the real language LUT.
3. `getStringLut` — for language code `n`, string LUT = LE16 at `0x48D4 + n*2`:
   - lang 0 (English): `0x284A`
   - lang 1 (Français): `0x542E`
   - lang 2 (Nederlands): `0x042C`
   - lang 3+: `0xFFFF` / `0x00F0` / `0x0000` … (not present)
4. For `i = 0..0x2FC`: pointer = LE32 at `stringLut + i*4`; decode until NUL,
   where a byte `>= 0xF0` begins a 2-byte `0xF0xx`/`0xF1xx` escape mapped via
   the char map (`js_strlen`/`js_strdup`/`js_strhex`). Break on invalid/out-of-range.

## Results

| Language | LUT | Strings | CSV |
|---|---|---|---|
| 0 English | `0x284A` | **634** | `92b_strings/strings_lang0.csv` |
| 1 Français | `0x542E` | **634** | `92b_strings/strings_lang1.csv` |
| 2 Nederlands | `0x042C` | **634** | `92b_strings/strings_lang2.csv` |
| 3–7 | invalid | 0 | empty CSVs |

First English entries: `English`, `Calculate`, `Complex`, `Statistics`,
`Distribution`, `Base-N`, `Matrix`, `Table`, `Vector`, `Ratio`, `Inequality`,
`Spreadsheet`, `Input/Output`, `Angle Unit`, `Number Format`, …
Last entries include `Define f(𝒙),g(𝒙)` and `Delete f,g Column` — showing the
`0xF0xx` escape decoding works (e.g. `Press [格式]` from `F120 F129`).

## Files

- Extractor: `/Volumes/System (USB)/tmp/dev92b/extract_strings_92b.py`
- Output dir: `/Volumes/System (USB)/tmp/dev92b/92b_strings/`
  (`strings_lang0..7.csv`, `summary.txt`)
- Font map source: the site's `public_font_map_dist.json` (saved by webfetch to
  `/Users/kin/.local/share/opencode/tool-output/tool_26db461da001QqlsOL1HvJQlq0`)

Command:
```sh
python3 /Volumes/System\ \(USB\)/tmp/dev92b/extract_strings_92b.py
```

## Honest notes

- The site's own auto-detect is wrong for this ROM's endianness; the working
  values above were verified empirically (LE16 gives valid pointers whose bytes
  decode to real English/French/Dutch words).
- Empty pointers (e.g. index 6/10/13/15) are intentional gaps; they are kept in
  the CSV so indices stay aligned with the firmware's string table.
- No ROM under `/Applications` was modified.
