# fx-92B Algorithm on the NORMAL fx-880BTG (EY-023B)

> **Status: PASSING (2026-12-15).** All 22 commands and both submenus, the
> full-expression path through the EY-023B's own evaluator (24/24 differential),
> the prompt/TOOLS/editor layouts, arbitrary-heading turtle, HOME exit, built-in
> modes, and the exact menu icon are live-verified on a *copy* of the stock
> NORMAL fx-880BTG (EY-023B) model in CasioEmuMsvc. A PASS row below means a
> fresh headless session actually produced the stated screen/marker result.

The goal is the **working** 22-command Algorithm app from
`examples/algorithm_880plus_exactstyle/` brought to the **normal** fx-880BTG
(EY-023B), wired to the EY-023B factory routines wherever behaviour matches —
most importantly its **real expression evaluator**. The visual style is the
original fx-92B one (ROM glyphs, `strings_lang0.csv` strings, pixel-derived
menu icon, original layouts). This is a *behavioural* port: factory routines
are substituted only with a differential-equivalence proof; otherwise the
verified 92B-derived body is kept.

## 1. Ownership / paths

| Item | Path |
|---|---|
| New project | `/Volumes/Code/Wiz/examples/algorithm_880_ey023b/` |
| This document | `/Volumes/Code/Wiz/docs/ALGORITHM_880_EY023B.md` |
| Scratch + live harness | `/Volumes/System (USB)/tmp/algo880_ey023b/` |
| Final ROM (on a copy) | `<project>/build/algorithm_final.bin` |

No edits to the Plus project, other examples, `compiler/**`,
`tools/rac-compiler/**`, emulator sources, or `/Applications`. The ROM under
`/Applications` was only read; all patching is done on copies. No commits or
pushes.

## 2. Build

```sh
cd /Volumes/Code/Wiz/examples/algorithm_880_ey023b
sh build.sh
```

`build.sh` runs `gen_strings.py`, then:

```
WIZ_ROOT=/Volumes/Code/Wiz build/wizc \
  --target cwapp_cwii \
  --rom /Volumes/System (USB)/tmp/algo880_ey023b/rom/880-original.bin \
  project.cwapplink -o build/algorithm_cwapp.bin
python3 finalize_rom.py
```

`--target cwapp_cwii` is the CWII / nX-U8 / EY-family `#cwapp` target. The
source is `#for 880` / `#cwapp 14 "Algorithm" algo_icon.png`; mode id **14**
is unused on the stock EY-023B mode table (ids present: 2,3,6,7,8,12,13,65,
68,69,74,75,79), mirroring the 92B Algorithm mode id. The linker discovers the
EY-023B signature sites from the ROM bytes (`cwmode --model 880 --info`:
mode table `0x6008`, string table `0x6338`, code end `5:4C28`) and installs the
app at `0x60008` with the new mode's icon/label data around `0x54D28`.

`finalize_rom.py` makes three post-link patches (all on the copy):

1. **Icon**: the exact 64×16 two-plane fx-92B menu icon (`icon_planes.bin`,
   derived pixel-for-pixel from the original page-2 screenshot) is written at
   `0x5C812` (plane 1) / `0x5C892` (plane 2), and the new mode's two 24-bit
   icon pointers at `0x54DF8` / `0x54DFC` are retargeted to them. On EY-023B
   `cwmode` leaves those pointers at a blank all-`FF`-derived bitmap
   (`0x54C28`/`0x54CA8`) which renders as a solid black block — a real
   fidelity bug found by live capture and fixed here. The pointer sites were
   located by reading the generated mode data (`cwmode --model 880 --info`:
   mode table `0x6008`, string table `0x6338`, code end `5:4C28`).
2. **MENU-key retarget** at three inlined checks: `KO 0x10→0x01`,
   `KI 0x80→0x40`. The stock cwapp runtime probes HOME/MENU at scan 24
   (fx-92B EY-007A); EY-023B has HOME at scan 57 like FY-523A. This is the
   identical three-site rewrite the compiler applies to `cwapp_880plus`, and
   is required for the app's `key()` loop to run on EY-023B.
3. **Evaluator shim**: the `eval_call(int,int){return 0x5A5A;}` stub is
   replaced with `POP ER0; POP ER2; PUSH LR; BL 0x17E56; POP PC`, calling the
   EY-023B **real** expression evaluator. (`0x17E86` was the Plus address.)

Payload **38,240 bytes** at `0x60008`, far below the 64 KB executable window
`0x60000..0x6FFFF`. Final ROM SHA-256:
`59c7ec9c3d04a682955cc02c306725c896012000d815240d23f2417b381f454b`
(build is deterministic; full report in `build/final_report.json`). Mode
installation is via `cwmode` inside the linker, applied to a **copy** of the
stock EY-023B ROM in scratch — `/Applications` is read-only and untouched.

## 3. Behavioural-equivalence proofs for every wired factory routine

| Factory routine / asset | EY-023B site | 92B reference | Proof |
|---|---|---|---|
| Expression evaluator | `0x17E56` | `0x16F16` | **24/24** differential corpus, fresh live 92B capture → live EY-023B shim; identical decoded value×100 for all 24 expressions incl. large values. See §4. |
| UN_00 ROM glyph table | signature `00 ?? 01 ?? 02 f2 b0 f4 d2 7c 78 02 c9` at `0x2BEB5`, table `0x4CC14` | `0x470D2` | 224 glyphs × 26 B extracted with the verified 10-bit unpacker; **byte-identical for all 57 glyph codes used by the Algorithm strings**; across the whole table only unused codes `0xE7/0xE8` differ (7 and 18 bytes). Evidence: `font_proof.json`. `exactfont.cwiz` is therefore the exact original glyph bits. |
| `#cwapp` mode install + icon | EY-023B mode table `0x6008`, string table `0x6338`, icon pointers `0x54DF8/0x54DFC` → `0x5C812/0x5C892` | 92B page-2 Algorithm slot | Live page-2 screenshot shows Algorithm at the bottom row; icon bytes are `icon_planes.bin` (the same 2-plane bitmap verified on the Plus port). Mode id 14 accepted; mode count 12→13. |
| cwapp `key()` runtime (MENU probe) | three inlined checks, retargeted | 92B scan 24 / FY scan 57 | Live navigation + all TOOLS rows reachable by key; see §5. |
| `exit()` / HOME trampoline | `cwapp_cwii` return block | 92B dispatcher return | Live HOME returns to the native menu and built-in Calculate still opens; see §5. |

### 3.1 Evaluator instruction comparison (context, not the proof)

Decoding 247 instructions of each evaluator with `nxu16`:

- 92B `0x16F16` vs EY-023B `0x17E56`: **247/247 instructions identical after
  normalizing PC-relative branch/call destinations and register names**.
- The only non-address immediate differences are `MOV R4,#4CH` (92B) vs
  `#AEH` (EY-023B) and `MOV R5,#18H` vs `#14H` — per-ROM internal workspace
  constants. All internal `BL` destinations are relocated to the EY-023B's own
  routines (e.g. `0x1700C`, `0x161CE`, `0x1806E`); the token decoder fact
  (`92B 0x209FC` = `880 0x251A6`) is noted for completeness — the port feeds
  raw tokens straight into the evaluator work buffer, so the decoder is not
  on this path.

The instruction similarity explains *why* the same ABI works; the
**behavioural proof is the differential corpus**, not instruction identity.

A whole-app binary diff between the EY-023B (`cwapp_cwii`) and Plus
(`cwapp_880plus`) builds found only three target-dependent sites: the reset
branch at `0x60070` (`B 0x63BA` vs `B 0x7480`, each the discovered firmware
reset for its own ROM), the three MENU-key checks (retargeted above), and the
evaluator BL (patched above). Everything else — the 22 commands, editor,
turtle, glyphs, strings and icon — is the identical verified body.

## 4. Evaluator differential test (PASS, 24/24)

Harness: `differential_ey023b.py`.

- **Phase 1** boots a clean fx-92B Secondaire model (copy), types each of the
  24 expressions in its Calculate app, and captures the editor token buffer
  at `0x9268` plus the raw 14-byte BCD Ans float. Evidence:
  `diff92/phase1.json`. This fresh capture is byte-for-byte identical to the
  earlier independent capture `algo880plus_full/diff/phase1.json`.
- **Phase 2** boots the ported EY-023B ROM, enters Algorithm, and for each row
  writes the exact 92B tokens to `0xC682`, raises `0xC681`, lets the app call
  the EY-023B evaluator at `0x17E56`, then reads the 8-byte little-endian
  value×100 at `0xC692`. Both sides are decoded with the same Python BCD
  routine, so equality proves behavioural equivalence.

| expression | 92B value | EY-023B result ×100 | status |
|---|---|---|---|
| 0, 1, 5, 14, 42, 100 | 0..1×10² | exact | OK |
| 2+3×4, 2×3+4, 1+2×3, (1+2)×3 | 14,10,7,9 | exact | OK |
| 1/2, 1/8, 3.5, 0.25, 10/4 | 0.5,0.125,3.5,0.25,2.5 | exact | OK |
| -5, 2-5, -0.5, -100 | negative | exact | OK |
| √4, 2³, 3² | 2,8,9 | exact | OK |
| 123456, 9999999999 | large BCD | exact (64-bit path) | OK |

**Result: 24/24 identical decoded outputs.** Evidence:
`diff92/results.json`, `diff92/phase1.json`. Re-run against the **final** ROM
(after the icon fix) with `--phase2-only` using the independently captured 92B
reference: again **24/24** matches, confirming the post-link icon/address
patches do not touch the evaluator path.

## 5. Live verification groups

Harness: a private copy of the harness prepared in
`/Volumes/System (USB)/tmp/algo880_exact_live/` (copied into this project's
scratch with `BASE` repointed). All key names are from the NORMAL 880 keypad:
physical **TOOLS = `P`** (casioctl code `0x55`), `Home`, `PageDown`, `Down`,
`Right`, `Return`. The route is **`Home, PageDown×2, Down, Right, Return`** —
on EY-023B Algorithm sits at page-2 bottom-middle (Math Box is bottom-left),
unlike the 92B where Algorithm is bottom-left. After mode entry the app's
`guard` deliberately swallows the first key; the drivers press `P` twice.

### Group 1 — core UI and engine (all PASS)

Evidence: `harness/verify_core_report.json` (fresh session per check).

| Check | Status | Live evidence |
|---|---|---|
| mode_in_menu | PASS | port ROM's native menu page 2 shows Algorithm (icon verified in `evidence/v_icon/`, selected state in `v_icon_algo_sel_lcd.png`) |
| exact_prompt | PASS | `Press [TOOLS] / to create / an algorithm.`; `evidence/v_prompt/` |
| tools_22_rows | PASS | rows 0,2,…,20,21 reachable via selection marker; `evidence/v_tools/` |
| tools_submenus | PASS | Background `0xC6E0 = 0,1,2,3`; Unit `0xC6E1 = 0,1` |
| expr_2plus3x4 | PASS | tokens `32 a6 33 a8 34` at `0xC700`; turtle x=96→**110** from the real 880 engine; `evidence/v_expr/` |
| turtle_heading | PASS | Move 20, Turn 45, Move 20 → x=130, y=18, heading=45; `evidence/v_turtle/` |
| home_exit | PASS | Home returns to native menu; `evidence/v_home/` |
| builtin_modes_intact | PASS | Calculate still opens after return; `evidence/v_home/` |

Menu icon: `evidence/v_icon/v_icon_page2_lcd.png` shows the arrow-in-box icon
at page-2 bottom-middle (Math Box bottom-left); `v_icon_algo_sel_lcd.png`
shows selected state. Both were captured with the final ROM.

### Side-by-side vs 92B screenshots

`harness/side_by_side.py` (LCD-crop ink IoU, threshold 110) produced
`harness/comparison_report.json` and `harness/comparisons/comp_*.png`
(original | EY-023B port | difference):

| Screen | 92B reference | EY-023B port | Ink IoU |
|---|---|---|---|
| Prompt | `explore/tools/02_algo_launch_lcd.png` | `v_prompt/v_prompt_lcd.png` | **1.000** |
| TOOLS top | `explore/tools/03_tools_top_lcd.png` | `v_tools/v_tools_top_lcd.png` | **0.876** |
| `2+3×4` argument | `full_expr/01_arg_lcd.png` | `v_expr/expr_arg_lcd.png` | **1.000** |
| `Move 2+3×4` editor | `full_expr/02_editor_lcd.png` | `v_expr/v_expr_editor_lcd.png` | **1.000** |
| RUN canvas | `full_expr/03_run_lcd.png` | `v_expr/v_expr_run_lcd.png` | **1.000** |
| Ask-and-Assign prompt | `ga/7_ask_menu_lcd.png` | `cmd07_Ask_and_Assign/arg_lcd.png` | **1.000** |

Non-zero mean pixel diffs come from the emulator's grey-level compositing,
not from different glyph shapes. The full menu screen is *not* compared by
IoU because the two models order the bottom-row modes differently (92B:
Algorithm left, Math Box middle; EY-023B: Math Box left, Algorithm middle);
the menu icon bitmap itself is the byte-identical `icon_planes.bin`,
captured in `v_icon/`.

### Group 2 — all 22 commands

`harness/verify_commands.py` (plus `finish_commands.py` for the three editor
operations) exercises every TOOLS row in a fresh session and records line
count / turtle / variable markers plus screenshots in `harness/evidence/cmd*/`.
Full report: `harness/verify_commands_report.json`.

### Final 22-row ledger

| # | Command | Status | Live evidence |
|---|---|---|---|
| 0 | Move | PASS | `2+3×4` via real 880 engine → turtle x=110; `cmd00_Move/`, `v_expr/` |
| 1 | Turn | PASS | heading 45 in `cmd01_Turn/`; arbitrary-heading run in `v_turtle/` |
| 2 | Direction | PASS | heading 90 in `cmd02_Direction/` |
| 3 | Go to x;y | PASS | two-stage entry → turtle (25,5) in `cmd03_Go_to_xy/` |
| 4 | Pen Down | PASS | line count 0→1, `cmd04_Pen_Down/` |
| 5 | Pen Up | PASS | line count 0→1, `cmd05_Pen_Up/` |
| 6 | Set Variable to | PASS | BCD var A `01 40 … 01 01` (=14) in `cmd06_Set_Variable_to/` |
| 7 | Ask and Assign | PASS | prompt screen (IoU 1.000 vs 92B), `cmd07_Ask_and_Assign/` |
| 8 | Comment | PASS | option menu → line, `cmd08_Comment/` |
| 9 | Show Result | PASS | value shown on RUN canvas, `cmd09_Show_Result/` |
| 10 | Style | PASS | option menu → line, `cmd10_Style/` |
| 11 | Wait | PASS | timed delay before RUN, `cmd11_Wait/` |
| 12 | Repeat | PASS | line count 0→2 (auto End), `cmd12_Repeat/` |
| 13 | Repeat until | PASS | line count 0→2 (auto End), `cmd13_Repeat_until/` |
| 14 | If Then | PASS | line count 0→2 (auto End), `cmd14_If_Then/` |
| 15 | If Then Else | PASS | line count 0→3 (Else + End), `cmd15_If_Then_Else/` |
| 16 | Execute | PASS | line count 0→1, `cmd16_Execute/` |
| 17 | Copy & Insert | PASS | line count 1→2, two identical Move 5 lines; `cmd17_Copy_&_Insert/` |
| 18 | Insert Row | PASS | line count 1→2; `cmd18_Insert_Row/` |
| 19 | Delete All | PASS | line count 1→0; `cmd19_Delete_All/` |
| 20 | Background submenu | PASS | 4 options via `0xC6E0`; `verify_core_report.json` |
| 21 | Unit Setting submenu | PASS | 2 options via `0xC6E1`; `verify_core_report.json` |

## 6. Honest scope

- Behavioural port, not an instruction-identical translation of the 92B
  bytecode. Every factory routine wired in has the equivalence proof in §3.
- No "Calculate-like" substitute: the real EY-023B engine at `0x17E56` is
  called for every argument evaluation.
- No dropped commands; all 22 TOOLS rows and both submenus are implemented.

## 7. Non-interference

Every write is under the two owned trees and the scratch path. `/Applications`
is untouched; no compiler/emulator/source files were edited; no commits.
