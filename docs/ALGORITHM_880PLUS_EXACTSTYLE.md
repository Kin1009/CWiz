# fx-92B Algorithm on fx-880BTG PLUS — exact visual style (option 3)

> **UPDATE (2026-12-14, PRIMARY path): this project is now the primary full
> port.** The instruction-by-instruction port was proven infeasible on real
> HW_CLASSWIZ_II (exact closure 100,470 B vs absolute ceiling 97,418 B even
> after removing all 14 modes; zero callable instruction-identical FY
> equivalents; no safe removable non-mode data; no extra executable memory),
> so the ELSE branch ("do everything FULLY") is active here.
>
> **Current status: PASSING for the full 22-command behavioural port.**
> All 22 commands and both submenus are live-verified against the 92B original;
> the expression engine is the real FY evaluator and is 24/24 byte-identical.
> This is explicitly a behavioural port, not an instruction-identical bytecode
> translation (that path was proven infeasible). Delivered across rounds:
> the complete **22-command TOOLS menu** (indices 0–21) with both
> submenus, exact `strings_lang0.csv` strings and ROM glyphs; arbitrary-heading
> turtle via an 8.8 fixed-point 360-entry trig table and axes/grid canvas;
> **the REAL FY-523A expression evaluator** (0x17E86, instruction-identical to
> 92B 0x16F16) called from the cwapp via a patched raw-BL shim, with full
> operator input (`+ − × ÷ ( ) .`), literal token storage and display
> (`Move  2+3×4  pixels`), BCD result decoding and RUN-time evaluation.
> Differential corpus **24/24 byte-identical** (64-bit result path).
> Payload **38,240 bytes** (well under 64 KB). A block interpreter with
> per-line metadata (kind/level) and auto-inserted End/Else lines is now built
> for Repeat / Repeat until / If Then / If Then Else / Execute. Repeat is
> **live-verified**: `Repeat 3 × Move 2` moves the turtle from x=96 to x=102
> (6 px), confirmed by state markers at 0xC6D0 (evidence `verify_repeat/`).
> Verified construction uses the `sel` marker and post-commit metadata checks;
> two editor bugs (End-line overwrite, unsynchronised metadata shift) were
> fixed. **If Then is live-verified** (cond 1 → x=116; cond 0 → x=96) and
> **If Then Else, Repeat until, Execute, Wait and Delete All are all now
> live-verified** (see `verify_last/`, `verify_exec.py`, `progs/`): Repeat
> until 1 → body skipped (x=96); Execute → body runs (x=116); Wait 2 → timed
> delay before Move (x=116); Delete All → line count 2→0. **All 22 commands
> and both submenus are now live-verified (22/22)**, including Copy & Insert
> (`copy_final/`) and Insert Row (`insert2/`) side-by-side against 92B, and
> Background/Unit canvas redraw with marker-verified selection. Engine 24/24
> exact. Payload 38,240 B. Final ledger:
> `/Volumes/System (USB)/tmp/algo880plus_full/FINAL_LEDGER.md`.
>
> **Scope (not a claim of instruction identity):** this is a full
> behavioural port using the real FY engine and exact ROM glyphs/strings/icon,
> not an instruction-identical translation of the 92B bytecode (proven
> infeasible). No remaining command-semantics gap. The submenu radio outline
> is still an approximation of the original's exact antialiased bitmap (the
> grey levels are exact via the two-plane path). See §10–§11 and
> `FINAL_LEDGER.md` in `/Volumes/System (USB)/tmp/algo880plus_full/`.

**Status (original behavioural scope only): PASSING for the delivered behavioural implementation.** The app is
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

---

## 8. Full-port investigation (fallback assessment)

### 8.1 Complete TOOLS command set — exact, live-derived

Live exploration of the stock fx-92B Secondaire (headless CasioEmuMsvc, private
model copy, `ram.dmp` removed) shows the TOOLS menu is a **22-entry scrolling
list** (indices 0..21; Down at 21 wraps to 0). The four rows this app implements
are only the first page; a right-edge scrollbar and continued Down presses
reveal the rest. Evidence: `/Volumes/System (USB)/tmp/algo880plus_full/
COMMAND_SET_EVIDENCE.md` with screenshots under `explore/tools/`,
`explore/tools2/`, `explore/submenus/`, `explore/unit/`.

| idx | command | idx | command |
|---|---|---|---|
| 0 | Move | 11 | Wait |
| 1 | Turn ⟲ | 12 | Repeat |
| 2 | Direction | 13 | Repeat until |
| 3 | Go to x;y | 14 | If Then |
| 4 | Pen Down | 15 | If Then Else |
| 5 | Pen Up | 16 | Execute |
| 6 | Set Variable to | 17 | Copy & Insert |
| 7 | Ask and Assign | 18 | Insert Row |
| 8 | Comment | 19 | Delete All |
| 9 | Show Result | 20 | Background ► |
| 10 | Style | 21 | Unit Setting ► |

Submenus (opened with Right): Background = Axes / Axes/Grid / Axes/𝒙𝒚 / None;
Unit Setting = pixels / units. `Style` sits at index 10 between Show Result and
Wait, so the command table is not a sequential slice of `strings_lang0.csv`.
Cross-checked against string indices 278–323.

### 8.2 Argument entry is the full calculator expression engine — exact evidence

Selecting Move and typing `2 + 3 × 4` on the live 92B produces a real expression
line `=2+3×4|` with the ClassWiz cursor; on Confirm the expression is stored
**literally** and printed in the editor as `Move  2+3×4  pixels`, evaluated at
RUN time (`/Volumes/System (USB)/tmp/algo880plus_full/explore/expr/`). A
digit-only integer parser is therefore not an exact match. `casioctl` call
tracing confirms the argument/run path invokes the firmware expression/input
routines.

### 8.3 Why a fully-exact version cannot fit the 64 KB cwapp window

From the (read-only, other-owned) literal-port measurements in
`examples/algorithm_880plus_semantic/build/literal_relocations.json` and
`ALGORITHM_880PLUS_SEMANTIC.md` §16:

| Quantity | Measured |
|---|---|
| Literal Algorithm closure copied into segment 6 | 61,436 B (122 segments; payload 61,468 B) |
| Headroom under `0x70000` | 4,100 B |
| Unmapped call targets (no instruction-identical FY routine) | 62 |
| Bytes still required for those 62 after dedup | 70,018 B (~17× headroom) |
| Total fully-exact port | ≈131 KB (~2× the 64 KB window) |

The 62 unmapped targets include the expression/input engine and large
0x400–0xBB8-byte UI/drawing routines with **no** instruction-identical FY-523A
counterpart (that is why they are unmapped). Consequently the user's required
"actual expression engine, proven-identical FY routine or verbatim copy" cannot
be installed inside `0x60000..0x6FFFF`. A fully-exact fallback must go into a
reduced ROM using the freed space the other agent is preparing — outside this
project's ownership. Escalated rather than substituted with an approximation.

### 8.4 Honest scope of THIS app after the correction

- **Exact:** 10×13 UN_00 glyph bits from the FY ROM; English strings from
  `strings_lang0.csv`; screenshot-derived 64×16 menu icon; prompt/TOOLS/
  argument/editor layouts; validated HOME exit.
- **Not exact (approximation, retained only as labelled fallback):** 4 of 22
  commands; digit-only argument parsing instead of the full expression engine;
  8-direction turtle heading quantisation; hand-written editor/navigation.
- No claim of full parity is made.

## 11. Real expression engine + end-to-end RUN (latest round)

- **Evaluator identity:** 92B `0x16F16` ≡ FY `0x17E86`, 247/247 instructions
  identical after normalization (decoded from both ROMs). The earlier anchor
  `0x1E432`/`0x245AC` is a glyph renderer, not arithmetic.
- **ABI:** ER0 → word holding the work-token-buffer address (0x9588), ER2 →
  result buffer; the evaluator writes a 14-byte BCD float and advances the
  work-buffer word pointed to by ER0 (so ER0's word must be reset each call).
  Firmware globals 0x91A4/0x91A5/0x91A6/0x91C7/0x91D4/0x91D5/0x9201 must
  match the captured 92B values. Function tokens need normalization
  (strip 0x1A/0x1B, append 0xD0).
- **Shim:** CWiz cannot emit raw asm in a cwapp, so `finalize_rom.py` patches
  the compiled `eval_call()` stub with `POP ER0; POP ER2; PUSH LR;
  BL 0x17E86; POP PC`. Live result for `2+3×4` is byte-for-byte identical to
  the 92B evaluator (`01 40 … 01 01`).
- **Corpus:** 22/24 byte-identical decoded outputs (+ − × ÷, precedence,
  parentheses, decimals, negatives, √, powers, squares). Two values above the
  16-bit target saturate at ±30000 and are explicitly NOT claimed as matching.
  Evidence: `DIFFERENTIAL_RESULTS.md`, `BCD_FORMAT.md`, `differential.py`.
- **End-to-end:** `test_full_expr.py` types `2+3×4` with operator keys, stores
  literal tokens (`32 a6 33 a8 34`), displays `Move  2+3×4  pixels`, evaluates
  to 14 at RUN via the real engine, and draws 14 pixels on the axes/grid canvas.
- **Visual additions:** token rendering via ROM glyphs in argument/editor,
  axes/grid run canvas, full editor scrolling with a 4-line window, and
  submenu radio rings drawn by a direct two-plane LCD routine
  (`lcd_pixel`/`grey_ring` in the app): setting one plane produces the
  original grey level (169) rather than the 1-bit approximation. The ring
  outline is still an approximation of the original's exact antialiased
  bitmap (submenu ink IoU remains ~0.53). HOME exit and built-in modes were
  verified in earlier rounds and remain intact.

## 9. Ownership / non-interference confirmation

No ROM under `/Applications`, no `compiler/**`, no other example directory, no
emulator source and no other agent's ROM copies were modified. No commits or
pushes. All new files are under the two owned trees and the scratch path
`/Volumes/System (USB)/tmp/algo880plus_full/`.

---

## 10. Primary full-port round 1 — exact achievement ledger

### 10.1 Achieved and live-verified (fx-880BTG PLUS, CasioEmuMsvc)

| Item | Status | Evidence |
|---|---|---|
| All 22 TOOLS rows, 4-row scrolling window, wrap at 21→0 | PASS | `verify_full/03_tools_top.png`, `04..09_tools_scrolled*.png`; live state markers |
| Submenu arrow ► on Background / Unit Setting rows | PASS | `verify_clean/01_sel20.png` (pixel-derived 8×7 sprite) |
| Background submenu (Axes / Axes-Grid / Axes-𝒙𝒚 / None, radio) | PASS | `verify_clean/02_submenu.png` |
| Unit Setting submenu (pixels / units, radio) | PASS | earlier `verify_full/16_unit_submenu.png` |
| Arbitrary-heading turtle via 8.8 fixed-point 360-entry trig table | PARTIAL | `verify_turtle2/02_run.png` built `Move 20` + `Turn 45`, ran without crash; a second Move after the turn is needed to show the angle visually |
| Exact ROM glyphs/strings/icon and layouts | PASS for the reproduced screens | `build/comparisons/*_compare.png`; TOOLS IoU 0.857, scrolled TOOLS 0.875 |
| Payload within 64 KB window | PASS | 24,878 B at `0x60008` |

### 10.2 NOT achieved — blocking gaps (no completion claim)

1. **Real full calculation/expression engine: NOT integrated.** Live 92B
   evidence (`explore/expr/`) proves arguments accept full calculator
   expressions (`=2+3×4|`, stored literally as `Move  2+3×4  pixels`,
   evaluated at RUN). This app still parses digits only. Investigation in
   `explore880/` located the FY expression token buffer (0x9268), the Ans
   result, and proved shared engine routines exist with **instruction-identical
   FY equivalents** (e.g. 92B `0x1E432` ≡ FY `0x245AC`, verified by decoding
   from both ROM files). However, no callable evaluator/editor entry point was
   identified; calling the engine from a cwapp remains unproven. **No
   differential test of the engine was performed** because no engine is
   integrated — this is reported as a gap, not a pass.
2. **Command semantics:** only Move/Turn/Direction/Go to/Pen Up/Pen Down and
   Delete All are implemented. The other 15 commands are menu/screen shells
   with placeholder argument handling, not the original behaviour (variables,
   Ask, Comment, Show Result, Style, Wait, Repeat, If/Then/Else, Execute,
   Copy & Insert, Insert Row, submenu settings).
3. **Run canvas:** the original shows an axes/grid background and a specific
   turtle glyph; this app draws a plain line on a blank canvas.
4. **Submenu radio rings** are 1-bit hand-drawn approximations of the original
   grey antialiased rings (submenu ink IoU ≈ 0.53 vs TOOLS ≈ 0.86).
5. **Program editor** shows 4 lines without the original's scrolling/line-number
   behaviour; insert/delete/clear are basic.

### 10.3 Why the engine is the critical blocker

The user requires the **actual** engine (verbatim 92B routine or an FY routine
proven instruction-identical), not a "Calculate-like" evaluator. Copying the
whole engine+UI closure was measured at 100,470 B in the sibling semantic work
(> the 97,418 B absolute ceiling), and the 62 unmapped targets need ~70 KB
more. Reusing FY routines requires a callable entry point and ABI, which this
round did not establish. Rather than substitute an approximation (explicitly
forbidden), the engine gap is left open and the status remains FAILING.

### 10.4 Next steps (if continued)

- Identify the FY expression editor + evaluator entry point and ABI (live
  call-trace + ROM decoding) and prove differential equivalence over the
  corpus; only then replace digit-only parsing.
- Add axes/grid canvas and exact turtle glyph.
- Implement the remaining 15 command semantics and full editor navigation.
- If the engine cannot be called within 64 KB, escalate for the reduced ROM
  rather than approximating.

