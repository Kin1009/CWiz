# Design and provenance — Algorithm cwapp

## Why a reimplementation

The donor analysis (`firmware-re/fx580/algo_port/docs/donor-analysis.md`)
concluded that the CY-23D Algorithm app is not a relocatable blob: 44 mode-ID
comparisons across all four banks, ~86 app-only shared functions, donor-specific
string/pointer tables and a mode ID of `0x0E` that would need renumbering to the
580 slot-D id.  The target-patch prototype
(`firmware-re/fx580/algo_port/docs/target-patch.md`) showed that slot 13 can
launch arbitrary bank-3 code, and `docs/CWAPP.md` shows that a single
`#cwapp 13 "Algorithm"` source produces a complete patched ROM with the right
mode descriptor and clean MENU/exit protocol.  This project therefore
reimplements the visible behaviour in CWiz rather than copying donor bytes.

## Observable donor behaviour used

Screenshots under `firmware-re/fx580/algo_port/donor/evidence/`:

* `CY-23D_step5_Return.png` — prompt: **"Press [OPTN] to create an algorithm."**
* `CY-23D_optn_editor.png` and `fx92p_optn_editor.png` — OPTN list:
  `1:Move`, `2:Turn`, `3:Direction`, `4:Go to x,y`.

No other donor UI is claimed to be reproduced.

## Architecture

`main.cwiz` is a small state machine over five views (prompt, editor, argument
entry, run, done).  `key()` is polled with the same held-key debounce as
`mathapp/main.cwiz`; the first event after launch is swallowed because the SIN
shortcut key is still held.  `mask_status()` is copied from that file (clear
`0xF800..0xF816` with `setStatus(..., LOW)`, then `renderStatus()`) and is
called both after key polling and after every draw, so modifier icons never
survive a render.

The editor inserts/edits/deletes lines in the compact token store
(`algo_program.cwiz`) and can run it.  The run (`algo_turtle.cwiz`) clears the
shadow buffer, walks the token stream and draws with the CWiz `line()` and
`pixel()` primitives, then `render()`s.  The four commands are the required
core; loops and branches are deliberately out of scope.

## Memory

`0xD600..0xD6FF` is a firmware-reserved algorithm window.  We use
`#avoidmem 0xD600 0xD6FF` so the compiler never auto-places globals there, and
access it with `peek`/`poke` through `rb()`/`wb()`.  Pins with `[[at]]` are not
used because cwapp only permits pins in `0xE820..0xEE00` (see
`mathapp/math_vars.cwiz` and `docs/AVOIDMEM.md`); this is the same workaround
mathapp uses.  Program bytes: `0xD600` count, then 20 × 5 bytes.  State markers:
`0xD670..0xD6FF` (see `algo_mem.cwiz` for exact offsets).

## Verification

`make pretest` runs `tools/drive_algoapp.py`, which boots headlessly, launches
slot 13 with MENU then SIN, screenshots the prompt, opens OPTN, types
`Move 10 / Turn 4 / Move 10`, runs it, then clears and types a second program
with `Go to x,y`, `Direction` and `Move`.  Each step is checked against RAM
markers and a screenshot; results are written to `build/evidence/drive_report.json`.
Nothing is claimed from an untested path.

## Scratch hygiene

All headless scratch (emulator control channel, app log, raw screenshots)
lives under `/Users/kin/Desktop/Wiz/temp/algorithm-app/`; only copied evidence
screenshots and JSON stay in `build/evidence/`.  Stock and donor ROMs and the
stock model are opened read-only and never modified.
