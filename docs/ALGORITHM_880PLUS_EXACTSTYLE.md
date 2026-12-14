# fx-92B Algorithm on fx-880BTG PLUS — exact visual style (option 3)

**Status: PASSING for the delivered behavioural implementation.** The app is
installed as a genuine `#cwapp` mode on the stock FY-523A firmware, and its
prompt, TOOLS menu, numeric-argument entry, command editor, turtle run and
HOME exit are reproduced with the original screens' glyphs, strings and
layout.  It is explicitly **not** an instruction-for-instruction translation
of the fx-92B bytecode: independent evidence (summarised in §7) shows FY-523A
has the Algorithm *sub-handlers* but **no top-level mode entry**, so a pure
factory-routine port cannot draw the prompt.  Every claim below is backed by
files under the owned project/scratch paths; nothing under `/Applications`,
`compiler/**` or `emulator/**` was modified, and no commits were made.

---

## 1. Ownership and paths

| Item | Path |
|---|---|
| New project | `/Volumes/Code/Wiz/examples/algorithm_880plus_exactstyle/` |
| This document | `/Volumes/Code/Wiz/docs/ALGORITHM_880PLUS_EXACTSTYLE.md` |
| Scratch / live model | `/Volumes/System (USB)/tmp/algo880plus_exactstyle/` |
| Final ROM | `<project>/build/algorithm_final.bin` |
| Live evidence | `<scratch>/live/evidence/` |
| Comparison images | `<project>/build/comparisons/` |

Only these two new trees were created; the earlier `algorithm_880plus` and
`algorithm_880plus_semantic` projects were left untouched and used only as
reference evidence.

## 2. Build

```sh
cd /Volumes/Code/Wiz/examples/algorithm_880plus_exactstyle
sh build.sh
python3 drive_live.py          # headless live proof on a private model copy
python3 compare_live.py        # side-by-side pixel comparison vs 92B shots
python3 verify_icon_live.py    # menu icon capture + comparison
```

Toolchain: `wizc --target cwapp_880plus --rom <stock FY-523A ROM>
project.cwapplink -o build/algorithm_cwapp.bin`, then `finalize_rom.py`.
The `#for 880` / `#cwapp 14 "Algorithm" algo_icon.png` directive installs the
mode; the linker discovered the FY-523A signature sites (mode count `0x230C`,
mode table `0x655E`, hooks `0x49E92`/`0x4A10A`, main `0x3D8FC`, first free
flash `0x5C812`) from the supplied ROM.

## 3. Visual fidelity: where the pixels come from

### 3.1 Font

Authoritative font map: `/Volumes/System (USB)/tmp/font_map_2level.json`
(site `https://h.20142022.xyz/2-level-font/`).  The original Algorithm
strings use EY/CY `UN_00` codes `0x10..0xEF` (224 glyphs, 10×13).

The FY-523A table was located by the site's CWII font signature
`00 ?? 01 ?? 02 f2 b0 f4 d2 7c 78 02 c9`, found at `0x2E469`.  Reading the
three little-endian immediate bytes at `signature-1` gives the 24-bit table
base **`0x53BD4`**; the fx-92B source table is at `0x470D2`.  Glyphs are
packed ten bits per 13-row word stream: glyph `code` starts at bit
`10*(code-0x10)`; each 16-bit row word is little-endian; bits `n..15` of
block `b` are followed by bits `0..(n+10-16)-1` of block `b+1`.

The site's own `clip()` reads the continuation at offset `(16-n)` of the next
block, which is wrong; correcting that off-by-`(16-n)` made every tested
glyph match the original screenshots pixel-for-pixel.  `gen_exactfont.py`
copies the corrected 224 glyphs (5,824 bytes) verbatim into `exactfont.cwiz`
as a `rom8` table.  `bigchar()`/`bigtext()`/`bignum()` in `exactui.cwiz` draw
directly from that table at 11 px advance, 14 px cap cell and a 16 px line
pitch — the geometry measured from the 92B screenshots.

A separate experiment, `gen_exactfont_from_shots.py`, derived the same glyphs
directly from original screenshots; it agreed with the corrected ROM
extraction and is kept as evidence (it is not used by the final build).

### 3.2 Strings

Exact English strings come from the fx-92B language-0 string table
(`/Volumes/Code/Wiz/docs/92b_strings/strings_lang0.csv`):

| Index | Bytes / text |
|---|---|
| 324 | `Press [TOOLS]` |
| 325 | `to create` |
| 326 | `an algorithm.` |
| 278 | `Move` |
| 279 | `Turn ` + `EA` (⟲) |
| 280 | `Direction` |
| 298 | `pixels` |
| 300 | `degrees` |
| 569 | `Confirm` |

`gen_strings.py` emits them as NUL-terminated `int[]` arrays because CWiz's
`char *` through a user helper renders garbage on this target (observed
live).  The visible TOOLS rows are `Move`, `Turn ⟲`, `Direction`, `Go to x;y`
— exactly the four rows in the 92B TOOLS screenshot.

### 3.3 Menu icon

The original 92B page-2 menu icon is the arrow-in-box (screenshot
`live92b/shots/03_pd2.png`).  The documented source range `0x46974` was
checked: its 0x100 bytes begin with zeros and the ASCII text
`Rectangular Color`, and they do not render as the arrow-in-box under the
documented two-plane layout — the earlier "pixel-identical" claim measured
byte equality of that range, not the visible icon.  We therefore derived the
64×16 two-plane icon directly from the original screenshot (`icon_planes.bin`,
four display shades mapped to plane pairs `bg=(0,0)`, `grey=(1,0)`,
`dark=(1,1)`, `separator=(0,1)`; MSB-first bits), and `finalize_rom.py`
writes it at the linker's icon address `0x5C812` (plane 1) / `0x5C892`
(plane 2).  Live page-2 screenshots show the correct arrow-in-box.

Thresholded comparison of the 64×16 icon cell reports 216 differing pixels
out of 1024; the difference is almost entirely the emulator's grey-level
compositing (our background renders 148–149 vs the 92B 170) and a small
sub-cell offset, not a different icon shape.  This is stated honestly; the
icon artwork is not claimed as byte-identical to the `0x46974` range.

## 4. What the app does

| Screen | Original behaviour reproduced |
|---|---|
| Prompt | `Press [TOOLS]` / `to create` / `an algorithm.` at the original x/y; TOOLS (P) or EXE opens the tool list. |
| TOOLS | Four rows with the selected row inverted across the full 192 px line; Up/Down move, digit 1–4 or EXE select. |
| Argument | `Move`/`Turn ⟲`/`Direction`/`Go to x;y`, `=n` with a `|` cursor, `pixels`/`degrees`, and the filled round selection pointer before `Confirm`. Empty input row is inverted; EXE highlights Confirm, EXE commits. DEL backspaces, `(-)` negates. |
| Editor | Commands printed in the original wording (`Move 5 pixels`, `Turn 90 degrees`), a separator line and the inverted current line. Up/Down select, DEL deletes, AC clears, EXE runs, TOOLS reopens the menu. |
| Turtle | SB2 canvas: 8-direction tracing from centre (96,32), Move/Turn/Direction/Go to x;y. |
| HOME | `exit()` restores the firmware stack and returns to the native menu; built-in modes (e.g. Calculate) still open. |

`Move 5` and `Turn 90` are both demonstrated live with multi-digit numbers;
negative values, backspace, `Go to x;y` two-stage entry, AC cancel and
program editing are implemented.

## 5. Live verification (CasioEmuMsvc, headless)

Model: private copy of stock `fx-880BTG PLUS`, `ram.dmp` removed, driven with
`casioctl`.  Driver: `drive_live.py`; results in
`<scratch>/live/evidence/drive_result.json`.  RAM state markers at
`0xC6D0` confirm view transitions (`00` prompt, `01` TOOLS, `02` argument,
`03` editor, `04` run).

| Check | Result | Evidence |
|---|---|---|
| Mode appears in native menu with arrow icon | PASS | `15_menu_icon.png`, `icon_result.json` |
| Prompt `Press [TOOLS] ...` | PASS | `02_prompt.png` |
| TOOLS menu, inverted selected row | PASS | `03_tools.png` |
| `Move` numeric entry `=5|`, `pixels`, pointer+Confirm | PASS | `05_arg_5.png`, `06_arg_confirm.png` |
| `Turn ⟲ =90| degrees` | PASS | `08d_turn_90.png` |
| Editor `Move 5 pixels` / `Turn 90 degrees` | PASS | `07_editor.png`, `09_editor2.png` |
| Turtle canvas run | PASS | `10_run.png` |
| HOME returns to native menu | PASS | `12_home.png` |
| Built-in Calculate opens after return | PASS | `13_calculate.png` |

Side-by-side comparisons against the 92B ground truth are in
`build/comparisons/*_compare.png` (original | live | difference).  Thresholded
ink IoU: prompt **0.970**, TOOLS **0.857**, `Move 5` argument **0.930**,
editor **0.865**.  The prompt differs in only 45 thresholded pixels out of
13,272 in the LCD rectangle.

### 5.1 Size

The app payload is **17,370 bytes**, linked at `0x60008` (segment 6), far
below the 64 KB executable window `0x60000..0x6FFFF`.  Final ROM SHA-256:
`3877fe42df95302865e248771b22359e30b6942c5a0138109a11fe1a90e408a4`.

## 6. Honest scope / limitations

1. **Behavioural, not translated.** The prompt/TOOLS/argument/editor/turtle
   loop is newly written CWiz; it reproduces the original pixels and
   behaviour but is not the fx-92B instruction stream.  This is the sanctioned
   option 3 and is not presented as a semantic-equivalence port.
2. **Visible TOOLS subset.** The four on-screen tools match the 92B TOOLS
   screenshot.  Other Algorithm command names exist in the 92B string table
   but are not reachable from this compact implementation.
3. **Turtle heading** is quantised to eight compass directions (a `Turn 90`
   step is exact; arbitrary angles snap to 45°), adequate for the demonstrated
   `Move 5` / `Turn 90` path but not a full floating-point turtle.
4. **Icon:** derived from the original screenshot and rendered correctly;
   not byte-identical to the `0x46974` range (see §3.3).
5. The status bar is blanked by the cwapp runtime's `mask_status()`; the
   original shows a slightly denser idle icon set.
6. No claim of a passing literal/semantic port is made here; see
   `ALGORITHM_880PLUS_SEMANTIC.md` §§11–15 for the evidence that those paths
   fail.

## 7. Why a factory-routine-only assembly port cannot work

The earlier semantic pass documented the blocker with disassembly and live
traces: FY-523A contains proven equivalents of the Algorithm *sub-handlers*
(`0xBCB2 ≡ 0xD1F8`, ENTER/LEAVE `0x9A6E`/`0x9A76`, getkey `0x22F38 →
0x29958`), but a normalised whole-body search found **no FY counterpart** for
the top-level routines `0xBBF8`, `0x2B276` or `0x42CDE` that draw the prompt
and run the key/render loop.  Copying the literal closure needed 61 KB and
still failed with 115 unmapped calls.  Therefore the small orchestration and
glyph loop here are necessarily new code; the ROM's own glyph bits and the
validated cwapp exit path are reused, and the exact visual style is achieved
by drawing from the extracted ROM font table rather than by calling a missing
factory UI entry.
