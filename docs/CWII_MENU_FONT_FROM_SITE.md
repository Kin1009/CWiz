# CWII menu font / centering derived from t.20142022.xyz

## The site's JS (https://t.20142022.xyz/main.js)

`main.js` is a self-contained browser-side CWII/CWX ROM toolkit. Relevant tools:

| Tool | What it does |
|---|---|
| Font Editor | Load ROM, choose CWII/VA (`font_type=0`), L8 (`1`) or LA (`2`). Codepoints `00xx` and `F0xx..F4xx`; glyph tables are discovered by byte signatures (`00 ?? 01 ?? 02 f2 b0 f4 d2 7c 78 02 c9` for `ne_00`, `00 01 0f 20 ...` for `ne_fx`). CWII glyph cells are **10×13** (and an 11×12 variant); L8 is 5×7, LA 5×9. `set()` writes a PNG glyph: **black pixel ⇒ ROM bit set**. |
| Local Strings Editor | Finds the language LUT by signature `5e f8 5e f4 05 f8 10 90 bb 91 ...`, then per-language string LUTs (`getUint32` little-endian), decodes `0xF0xx` escapes through `public_font_map_dist.json`, dumps/imports CSV. |
| General Menu Editor | Finds menu base from signature `00 82 e9 90 9f ff 00 03 25 f0 06 e2 01`, walks 6-byte menu records / 6-byte items, edits key/condition/text pointer. |
| Main Menu Editor | Finds **MenuBase1** (icon table) and **MenuBase2** (label table) by signatures; each icon entry is two 24-bit plane pointers + mode byte (8 bytes), each label pointer is `MenuBase2 + index*4 + language*0x3C`. The full item is 64×29: icon rows 0..15 (two bit-planes), label rows 16..28 (64×13, 1bpp). `setMainMenuLabel()` writes a ROM bit for each **black** pixel. |
| KBD Patcher | Signature-driven keyboard/emulator patcher (`ki_mask`, `ko_0`, `delay`, `tick`, `is_key_available`, `exit`, `enter`, `wait_key`, `emu_scan_key`, `render_copy`), patches `wait_kiko_v2`, optional shutdown logo at `0x5CC70` and shutdown routine at `0x5CBB0`. |
| ROM Info / Checksum | ROM DB search; checksum for CWX (`0x3FFF6`) and CWII (`0x5FFF6`, word-wise little-endian subtraction over `0x0..0xFC00` and `0x10000..0x5FFF6`). |

The earlier `cwii_rom_tool.py` already implements this site's signatures/checksum; this analysis cross-validates it.

## Exact font and centering (from the 10 attached `main_menu_item*.png` exports)

Each export is 64×29: 64×16 two-plane icon on top, 64×13 label below. The
built-in labels are **not** left-aligned: their ink is centered near x≈30.5.

Measured ink bounds (x) of the supplied exports:

| Label | ink x | width | center |
|---|---|---|---|
| Calculate | 6–54 | 49 | 30.0 |
| Statistics | 7–52 | 46 | 29.5 |
| Table | 16–44 | 29 | 30.0 |
| Ratio | 17–43 | 27 | 30.0 |
| Math Box | 6–54 | 49 | 30.0 |

Algorithm derived: render with the ROM's own proportional glyphs and advances,
find the visible ink min/max, then shift so the ink center is **30.5**; align the
glyph top to row 0 of the 13px label. Text is black-on-white because `pack_set4`
sets a ROM bit for dark pixels.

Glyph bitmaps **and advance widths** were lifted directly from the eight stock
name bitmaps in the EY-007A ROM (addresses `0x4CC82, 0x49B74, 0x4F3C0, 0x4A4AA,
0x480BA, 0x4A2B2, 0x49CA8, 0x461B4`) rather than approximated with a system
font. This is true text-to-image: the generated pixels use the same glyph
bitmaps as the reference pictures.

## Implementation

`/Volumes/Code/Wiz/examples/dev92b/make_mode_label.py` implements the above and
`build_hybrid_92b.sh` now calls it, so the added `hexEdit` mode label is
pixel-styled and centered exactly like `Calculate` / `Ratio` / `Math Box`.

Verified live in the newly built CasioEmuMsvc:
`/Volumes/System (USB)/tmp/finalhex/menu-z.png` and
`/Volumes/System (USB)/tmp/dev92b/hexhybrid-newui/final-menu-z.png`.

## Honest remaining issue

Launching the added mode from the hybrid ROM shows the editor's text garbled,
while the **same flat `hex_editor_92b_dev.bin` booted as the whole ROM renders
correctly** (`/Volumes/System (USB)/tmp/flat-check/boot-z.png`). The hybrid
firmware hands off with a different display/font state, so the program's
`print()` output is interpreted with the wrong font size. The menu entry itself
and the exit-to-menu trampoline are correct; fixing in-app rendering requires
either setting the CWII font-size state on entry or drawing text with the
program's own pixels. Not solved here; no fake screenshot is claimed.
