# MASTER PROJECT HISTORY — CY‑23D / fx‑580VN X / fx‑92B Secondaire

**Scope:** the complete work arc in this session, from the CY‑23D/580 keyboard-parity
work through the Hex Editor, compiler/IDE, ROP research and the verified RAM chain,
to the current (in-progress) fx‑92B Secondaire porting workstreams.

**Compiled:** 2026‑12‑12. **Primary deliverable:** `/Volumes/System (USB)/MASTER_PROJECT_HISTORY.md`
(optional copy: `/Volumes/Code/Wiz/docs/PROJECT_HISTORY.md`).

**Method:** this document is assembled from on-disk evidence only — the `*.md`
reports under `/Volumes/System (USB)/tmp/` and `/Volumes/System (USB)/`, the
source trees under `/Volumes/Code/Wiz/compiler/src`, `/Volumes/Code/Wiz/examples/cwapplink`,
`/Volumes/Code/Wiz/tools/rac-compiler/cy23d`, `/Volumes/Code/Wiz/examples/dev92b`,
and the archive `/Volumes/System (USB)/CY23D_MODDED/`. Where reports describe
earlier builds and hashes, both the historical and current on-disk values are
given. Nothing is claimed as complete unless a report says so; the 92B work is
explicitly marked in progress.

---

## 0. Current state at a glance

| Area | State | Anchor evidence |
|---|---|---|
| CY‑23D ↔ 580 keyboard parity | **Complete, verified** | `/Volumes/System (USB)/tmp/keyboard_final_report.md`, `FINAL_STATUS.md` |
| CY‑23D Hex Editor (`#patch`-generated, no ROM-text patches) | **Working, verified live** | `/Volumes/System (USB)/tmp/final_all_deliverables.md`, `INJECTION_MODE_REPORT.md`, `WORK_SUMMARY.md` |
| Compiler / IDE tabs, diagnostics, CY23D RAC model | **Complete** | `/Volumes/System (USB)/tmp/ide_tabs_fix_report.md`, `CY23D_ROP_COMPILER.md` |
| 580→CY‑23D gadget map + full disassemblies | **Complete (read-only research)** | `/Volumes/System (USB)/tmp/GADGET_CONVERSION_580_TO_CY23D.md`, `disas-*-readme.md` |
| Real RAM ROP chain "hi world" at `E9D4` | **Verified live** (PC/SP trace + screenshots) | `/Volumes/System (USB)/tmp/CY23D_RAM_CHAIN.md` (= archive `CY23D_ROM_CHAIN.md`) |
| Archive of modded CY‑23D ROMs | **Present** | `/Volumes/System (USB)/CY23D_MODDED/` |
| fx‑92B Secondaire Hex Editor / KeyTest port; startup erase patch; CWII poweroff tool | **IN PROGRESS — not complete** | `/Volumes/Code/Wiz/examples/dev92b/`, `/Volumes/System (USB)/tmp/dev92b/` |

Current canonical ROM in the archive and in `/Volumes/System (USB)/tmp/hexpatch-final.bin`
is **identical** (SHA‑256 `a750533f93d68100f36486f5a5745f11cc79fae830db9120f75956a801393297`).
The stock CY‑23D ROM used for read-only cross-checks is
`/Volumes/Code/Wiz/CY-23D/rom.bin` (SHA‑256 `229e3825d977b302106aae3cfb8d44f4914d2066c97629c01bd478ed88ba2beb`).

---

## 1. CY‑23D / fx‑580VN X keyboard parity work

### 1.1 Problem and discarded approaches

`casioctl key press <key>` originally used `IKeyboard::PressCode(code, true)` with
**no scheduled release**, so the key stayed held. CY‑23D firmware auto-repeats a
held key at ~8 Hz (500 ms hold → `5555`) while fx‑580VN X repeats at ~1 Hz
(500 ms → `5`, 2 s → `55`). Ten rapid `key press 5` commands therefore produced
ten digits on CY‑23D. Source: `/Volumes/System (USB)/tmp/keyboard_final_report.md`.

ROM-level attempts were tried and **reverted** because they made repetition worse
(`/Volumes/System (USB)/tmp/keyboard_adapt_research.md`):

* `0xCE28` BEQ→BNE: held `5` → `555` (worse).
* `0xB230` `MOV R0,00`→`03` (F018=03 like 580): held `5` → ~20 digits (worse).
* `0x2D51A` duplicate-event skip (`0B C9`→`35 C9`): held `5` → `55` (worse).
* SHIFT-only latch at `0x31620`→code cave `0x3FB22` was installed in one build and
  verified (`D110=0x0a` on four press/release cycles) but is a one-shot approximation:
  580 toggles `0x08→0x00→0x08` on separate presses while the latch keeps bit 3 set
  until another key is pressed; no release-detection site was observable via casioctl
  (`/Volumes/System (USB)/tmp/keyboard_final_state.md`).

Key-scan routines themselves are byte-for-byte equivalent between the ROMs
(580 `0xD38E`/CY `0x1E772`; `0xE826`/`0x25024`; `0x2F5E8`/`0x3D556`;
`0xAD92`/`0xCD6A`), as is the new-key-vs-held gate (580 `0x25DF0–0x25E16` vs CY
`0x2D514–0x2D53A`) and the SHIFT handler (580 `0x25EB8` vs CY `0x2D5EC`). The only
concrete init difference found was `F018=03` at 580 `0xA08A` vs `F018=00` at CY
`0xB230`. An exhaustive 128-position matrix sweep (ki 0..7, ko 0..15) never changed
`D112` from `00`, so the SHIFT-flash symptom could not be reproduced via casioctl;
KI8/KO1 (`0x18`) also produced no SHIFT indicator on either ROM.

### 1.2 The implemented fix (host/Ctl layer)

Built from `/Volumes/Code/CasioEmuMsvc-Mod` with
`cmake --build build --target CasioEmuMsvc casioctl -j8`.

1. **Press/release-aware gate** in `src/Plugin/PluginApi_Impl.cpp`: per-key state
   `{down, last_up}` keyed by `(ki, ko)` under a mutex; a down is rejected when the
   key is already down or within a debounce window of its last up; an up is
   idempotent and stamps `last_up`. Exported as `KeyboardGateAllowsEvent` /
   `KeyboardGateResetAll` in `PluginApi.h`. `ReleaseAll()` and
   `KeyboardGateResetAll()` clear state **without arming the debounce** (`last_up`
   set to a safe past timestamp). Every event is logged with source tags.
2. **Complete taps** in `src/Ctl/CtlCommands.cpp`: `key.press` schedules an
   automatic release — initially **50 ms** (empirically 40/60 ms gave one digit,
   80 ms+ started repeating), later shortened to **10 ms** at user request.
   `key.hold` remains a genuine held key. `CtlServer` drops pending scheduled
   releases on `key.releaseall`.
3. **Diagnostics:** new `key events` command reports all down/up edges, their
   source and a suppressed counter.
4. **Faster response refinement (2026‑12‑09):** release debounce 70 ms → **0 ms**;
   CY ROM clear patches at `0x36A58`, `0x37F9C`, `0x29DCA`, `0x2FF76`, `0x332B4`
   restored to stock (`C8 02`) so AC/clear works everywhere.

### 1.3 D180 clear / app-entry preservation

The clear-preservation work is documented in
`/Volumes/System (USB)/tmp/ram_clear_disable_final.md` and `menu-states.txt`
(`/Volumes/System (USB)/menu-states.txt`, raw before/after D000.. dump):

* **Patch A — preserve `D180–D247` (input area):** zero-length the memsets (count
  R2=0) at `0x36A59`, `0x37F9D`, `0x29DCA`, `0x2FF76`, `0x332B4` (`C8`→`00`).
* **Patch B — preserve `D392–D611` (history):** move clear starts to `0xD612` at
  `0x2D526`, `0x2AE80`, `0x25DB4`, `0x2E988`; NOP the two clears entirely inside
  the range at `0x0B000` and `0x3DBC2`. Boot reset `memzero(D000,0x13E4)` at
  `0x2D8E2` was deliberately **not** patched.
* Evidence: marker bytes at D180 (`41 42 43 44`) and D392 (`DE AD BE EF`)
  survive MENU and app launch; D180 changes only because a keypress itself writes
  into the input buffer. Verified app-entry preservation `35000000 → 35000000`
  (F3/Down/Return). A one-press D180 trace: after clear `00000000`, press `5`
  → `35000000`, explicit release → **no second insertion**, press again →
  `35350000…`.
* Final installed CY‑23D ROM used the `noclear-verified` variant (27 bytes changed
  vs stock; clear-preservation patches at `0xB000`, `0x25DB4`, `0x29DCA`,
  `0x2AE80`, `0x2D526`, `0x2E988`, `0x2FF76`, `0x332B4`, `0x36A58`, `0x37F9C`,
  `0x3DBC2`), but later refinement restored the five input-clear bytes to stock so
  AC/clear works and app entry still preserves D180. Note: NOPing `ST R0,D180` at
  `0xDBE6` **breaks** the MENU exit, so that site was left untouched.
  Source: `keyboard_final_report.md`, `/Volumes/System (USB)/tmp/cy23d_menu2_final_report.md`,
  `/Volumes/System (USB)/tmp/final_goal_report.md`.

### 1.4 Verification evidence and report paths

```
CY-23D:  PASS 50 / 50  FAIL []   pc 45344 (0xB120), run_mode stop
580:     PASS 50 / 50  FAIL []
10 rapid `key press 5` -> identical `5555555555` on both models
ONE-PRESS-PER-KEY: 50 / 50 FAIL []
FINAL SWEEP PASS 50 / 50 FAIL []
```

A late regression (every press suppressed) was traced to `KeyboardGateResetAll`
using `time_point::min()`, which overflows `now - last_up` and permanently arms the
debounce; it was replaced with `KeyClock::now() - 70ms - 1s`, rebuilt and
re-verified 50/50.

Screenshots: `/Volumes/System (USB)/tmp/gate6-cy-z.png`, `gate6-580-z.png`
(ten `5`s), `single-58164-z.png`, `hold-58164-z.png`, `hold-580-z.png`,
`hold-580-2s-z.png`. Report paths:

* `/Volumes/System (USB)/tmp/keyboard_adapt_research.md` (ROM-equivalence research; both ROM patches reverted)
* `/Volumes/System (USB)/tmp/keyboard_final_state.md` (SHIFT gate state)
* `/Volumes/System (USB)/tmp/keyboard_final_report.md` (host/Ctl fix + sweeps)
* `/Volumes/System (USB)/tmp/FINAL_STATUS.md` (consolidated 2026‑12‑09 status)
* `/Volumes/System (USB)/tmp/glitch_fix_report.md` (MENU glitch / short-hold fix in the key-test ROM: source delay 400→80, `__cwapp_return` BL `__clear` + BL `__render` before `pop pc`)

**Known non-blocker:** a deliberately held key still repeats faster on CY‑23D
(~8 Hz) than on 580 (~1 Hz). This is firmware repeat-rate behavior, not an
edge/gate error; no unverified claim is made about fixing it.

**Deployment note:** the gate lives in the rebuilt binaries
`/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app` and
`/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl`. The stock
`/Applications/CasioEmuMsvc.app` binary was deliberately left untouched (580
baseline).

---

## 2. Hex Editor CY‑23D — full workstream

Canonical source: `/Volumes/Code/Wiz/examples/cwapplink/hex_editor_580_patch.cwiz`
(identical copy archived at `/Volumes/System (USB)/CY23D_MODDED/hex_editor_580_patch.cwiz`).
Key-test source: `/Volumes/Code/Wiz/examples/cwapplink/keytest_exitfix.cwiz`.

### 2.1 Generalized CWX app-entry discovery — no hardcoded addresses

The user's task shorthand mentions `cwx_analyzer.py`; **no file with that name exists
on disk**. The implemented generalized discovery is the C++ module
`/Volumes/Code/Wiz/compiler/src/cwx_find.cpp` + `cwx_find.hpp` (untracked in git at
the time of writing). Its contract is documented in `main_wizc.cpp:37–44`:

> "A CWiz source with `#patch cwreloc1` is instead compiled at origin 0 with … a
> `.patch.json` descriptor records every discovered address. … **No ROM addresses
> are hardcoded in the compiler.**"

`cwx_find.cpp` finds the compiler's own `__wiz_halt` self-branch in the relocated
blob, derives the home entry from the **stock slot-2 entry's absolute branch**, and
emits a **40-byte exit stub** (0x28 bytes) that restores mode/key state and
redirects the halt — rather than embedding constants. The `bank` comes from the
target `rom_seg` (1 for `cwreloc1`); `slot` is 1-based (`cwx_find.hpp:102`).

Current descriptor `/Volumes/System (USB)/CY23D_MODDED/hexpatch-final.patch.json`
(= `/Volumes/System (USB)/tmp/hexpatch-final.patch.json`):

```json
{"tool":"wizc #patch","dispatch_case":0x32E9A,"old_entry":0x34E80,
 "new_entry":0x117B6,"halt_addr":0x11906,"return_addr":0x3B240,
 "exit_stub":0x149E6,"exit_stub_size":0x28,"blob_base":0x11784,
 "blob_size":0x325A,"blob_entry":0x32,"slot":2,"mode_code":"C4",
 "menu_base":0x906A,"mode_count_addr":0x4328,"dispatch_loop":0x32E2C,
 "relocations":{"B":352,"BL":266,"data":32,"data_start":0x2420},
 "menu_name":"Complex","family":"CWX","tag":"CY-23D--"}
```

The earlier report `/Volumes/System (USB)/tmp/final_all_deliverables.md` recorded an
earlier build with `blob_size 0x2F88`, `exit_stub 0x14714` and full-ROM SHA‑256
`781cef02aabcd86eb4e19707c8005bf9103fa3e928b1e89cf94f9e4e68fd614f`; the current
archive ROM is the optimized/ROP-pivot build `a750533f…393297` used for the
verified RAM chain (§4.4).

### 2.2 Directives: `#patch cwreloc1`, `#patch addf4table`, shared runtime

* `#patch cwreloc1` — compiles an origin-0 image with `rom_seg=1` (bank‑1 DSRI),
  relocates the blob into a discovered ROM cave, patches the menu slot and emits
  `<source>.patch.json` (`cpre.cpp:949–956`, `build.cpp:637–641`,
  `targets.cpp:47`, `directives.cpp:54–56`, `main_wizc.cpp:37–44`).
* `#patch addf4table` — forces the Vietnamese `F4xx` glyph tables into the build
  (`force_f4_tables`; `cwiz.cpp:2987`, `cwiz.hpp:35`, `cpre.hpp:53–54`).
* **Shared runtime is the default** for `.cwiz` projects; opt out with
  `#nosharedruntime` (or `#sharedruntime off/no/0`); legacy `.wz` projects fall back
  automatically. A test asserts default build == explicit `#sharedruntime` build
  (`cwlink.cpp:149–177`, `directives.cpp:77–80`, `WORK_SUMMARY.md:24–28`).

### 2.3 Font/string rendering fixes

* **`is_text()` recognizes `char*`** — parameters, locals and arrays now dispatch
  `print()` to `text()` instead of `num()`. Before, `print_ram(int x,int y,char *s)`
  emitted `BL f_num` and printed the pointer as a decimal number
  (`final_all_deliverables.md:50–52`).
* **Bank-aware `__rpeek`** — RAM (`>=0xD000`) is read without DSR, ROM strings with
  `DSRI _ROMSEG`. This fixed both halves of the original bug: the ROM literal
  `"pos:"` now reads bank 1 correctly, and RAM char arrays (`status`, `line1..`,
  `addr1..`) are read from RAM. For `cwreloc1` the read is inlined with
  `CMP R1,#0D0H` / `BGE ram` / `DSRI #1; L R0,[ER2]` so it also works where no
  `_ROMSEG` label exists (`cwiz.cpp:5257–5280`, `final_all_deliverables.md:53–56`).
* Earlier in the work, the DSRI fix for the key-test app was a post-pass on the
  generated assembly (`DSRI #1` before the font load, `DSRI #0` after); see
  `/Volumes/System (USB)/tmp/cy23d_clear_text_final.md` and `cy23d_keytest_final.md`.

### 2.4 RAM reservation, `#avoidmem` and the multi-window allocator

The canonical source declares:

```
#avoidmem 0xD000 0xD16B     // firmware app stack
#avoidmem 0xDBD0 0xDBDF
#avoidmem 0xDBE0 0xDBE7
```

(`hex_editor_580_patch.cwiz:4–8`; parsing in `cwiz.cpp:3064–3135`, directive docs in
`/Volumes/Code/Wiz/docs/AVOIDMEM.md`).

`E9D4–ED7F` is the documented CY‑23D cwapp stack/injection scratch window
(`targets.hpp:70–71`, `kCwappStackInjectLo/Hi`; `/Volumes/System (USB)/tmp/CY23D_ROP_LAUNCH.md` §5.1).
To keep cwapp builds working while that window is reserved, the bump allocator was
generalized from one window to several disjoint windows
(`/Volumes/System (USB)/tmp/allocator_fix_report.md`):

* `Target` gained `std::vector<std::pair<int,int>> alloc_windows` (both trees).
* `TARGET_CWAPP` uses three safe windows: `0xDBE8–0xDDD2` (scratch above app stack),
  `0xE822–0xE9D3` (ordinary globals) and a sliver between the stack and firmware‑reserved
  `EDE0–EFFF` — reported as `0xED8A–0xEDDF`, later refined in `WORK_SUMMARY.md` to
  `0xED80–0xEDDF` with the reserved window `E9D4–ED7F`. None overlaps the reserved window.
* `alloc()`/`alloc_bytes()` (`cwiz.cpp`, `wiz.cpp`) require an object to lie wholly
  inside one window and continue to the next otherwise; legacy targets keep byte-for-byte behavior.
* `build.cpp::finish` sets `__HEAP_HI` to the end of the finishing window; smoke build:
  `__HEAP_LO=E99E`, `__HEAP_HI=E9D3`, preserve state at `E8FC`.
* `test_preserve.cpp` moved the preserve-data address off `DBE8` to `F060` and added
  three checks that the heap stays clear of the reserved window.
* Golden cwapplink fixtures were regenerated: `golden_2.txt → 76f9226a…49028`,
  `golden_13.txt → e4c363cf…b6739` (allocator report). They were regenerated again
  after later codegen changes; current on-disk `output_sha256` values are
  `d534b01ddd253c38c640cae9b2a7f8567ce9d371d0648521efd1e3c83e9b2a65` (`golden_2.txt`)
  and `5d15660bd6c8c026ee4a873b0353e1a27c985b3d09eac3e232f2ca4c1c99839d` (`golden_13.txt`);
  the git baseline was `41c8bafa…05c18` / `c0f09678…a11b1a`.

### 2.5 Editor behavior

* **4-row display:** `drawScreen()` loops `r < 4`; four buffers `line1..line4` /
  `addr1..addr4`; addresses at x=0, hex bytes at x=30+n*18, status at y=32
  (`hex_editor_580_patch.cwiz:15–24, 228–235, 318–330`).
* **Inverse-video selected cell:** `drawSelection()` paints both 6×8 cells black and
  redraws the glyphs in white from the font bits; `restoreSelection()` repaints only
  the two previously selected glyphs — a key part of the 5–8× navigation speedup
  (`WORK_SUMMARY.md:8–10`, source lines 370–390).
* **Injection mode (OPTN item 4):** five-entry OPTN menu (`1. Jump to ...`,
  `2. Exit`, `3. Execute ROP`, `4. Injection mode`/`4. Normal mode`, `AC: back`).
  State: `injectMode`, `injAddr` (plain decoded address), `injValue`, `injCount`
  (0..3 address digits, 4..5 value digits, 4 = ready for next value), buffers
  `injAddrHex[5]`/`injValHex[3]`, entry `injEnter()`, dispatch `injectKey(int k)`.
  Four hex digits build the address, the next two build the value and call
  `poke(injAddr, injValue)`, then auto-increment with clamping at `0000`/`FFFF`
  (no wrap). `DEL` backspaces one digit; `AC` returns to normal mode; `MENU` still
  performs `restoreMenuState()` and exits. Display is exactly two lines
  (`Address: XXXX`, `Value: XX`). Full diff and live screenshots (inject-run
  shots 06–35) are in `/Volumes/System (USB)/tmp/INJECTION_MODE_REPORT.md`.
* **Jump fix:** addresses are decoded with `addrDecode()` rather than the old encoded
  form whose XOR-adjusted high digit dropped low digits for addresses ≥ `0x8000`
  (`E9E0` became `E000`); `parseJumpDigits()` and a clamp at `0xFFC8` handle the
  jump path (`INJECTION_MODE_REPORT.md` §4 diff, source lines 487–542).
* **Key-label removal:** an earlier revision displayed `keyLabel(k)` for non-hex
  keys (`/Volumes/System (USB)/KEYMAP_RETURN.md` documents the compiler builtin
  `char *keyLabel(int k)` backed by `rom8 char _key_labels[512]`, with user-corrected
  labels `001D→AC`, `0022→x^n`, `0011→x`, `0030→ALPHA`, `0038→SHIFT`, `0018→MENU`).
  The **final canonical source no longer calls `keyLabel`** — non-hex keys are
  simply ignored — so runtime key-label display was removed while the compiler
  builtin remains available (`hex_editor_580_patch.cwiz:610–617`).
* **Fast scroll:** `scrollUp()`/`scrollDown()` regenerate the four rows directly from
  the new base address instead of shuffling line buffers; the optimized build uses
  `restoreSelection()` (two glyphs), `_hspan` span clears instead of per-pixel
  `clear_rect`, status clears only the nibble cell; codegen drops `PUSH ER0;POP ER0`
  no-ops and `PUSH LR` for leaf functions. Net 5–8× fewer executed instructions on
  navigation/edit paths, pixel-identical output (`WORK_SUMMARY.md:3–17`).
* **Arbitrary ROP base:** the builtin `ropPivot(addr)` accepts either a literal (emits
  `MOV R14,#lo; MOV R15,#hi; MOV SP,ER14; POP PC`) or a runtime expression evaluated
  into `ER0` (`cwiz.cpp:5217–5232`). The CY23D RAC model defaults `#org` to `0xE9D4`
  and launcher base to `0xD180`, overridable (`CY23D_ROP_COMPILER.md` §1–2).
* **Clean MENU exit and state restore:** `isMENU(k) → restoreMenuState(); return;`
  with `poke(0xD0CE,0x26)`, `poke(0xD0D3,0x00)`, `poke(0xD121,0x00)`
  (`hex_editor_580_patch.cwiz:574–598`, `keyboard_final_report.md`,
  `/Volumes/System (USB)/tmp/menu_exit_both_apps_final.md`). The `#patch` pipeline's
  generated exit trampoline restores the stock mode/key mask state
  (`D111=c1, D113=00, F042=FF, F044=80, F046=7F`) and returns to the firmware home
  entry (`0xB120` idle / `0xA1CE` in the earlier manual builds), with no hang and no
  `0x0B4EE` trap. Key-test MENU exit writes `E600=0x18` and shows a clear `0018`.

### 2.6 Build and verification

```
/Volumes/Code/Wiz/build/wizc examples/cwapplink/hex_editor_580_patch.cwiz -o final.bin
    [cwreloc1 slot 2] 37 variables, 262144 bytes ROM
/Volumes/Code/Wiz/build/wizlint ...   0 error(s), 1 warning(s), 12 note(s)
/Volumes/Code/Wiz/build/wiztests     923 checks, 0 failure(s)   (KEYMAP_RETURN.md)
```

Live evidence: hex dump shows `0000 DA F0 EC B4 …`, status `pos: 0000`; inverse-video
cell, two-digit byte edit (`DA→00`, `pos: 0001`), key edit, clean F3/MENU exit.
Report paths: `final_all_deliverables.md`, `INJECTION_MODE_REPORT.md`,
`allocator_fix_report.md`, `WORK_SUMMARY.md`, `KEYMAP_RETURN.md`, `menu2_*.md`,
`final_goal_*.md`, `ram_clear_disable_final.md`, `glitch_fix_report.md`.

---

## 3. Compiler / IDE fixes

### 3.1 Output / Problems / Wiz Output tabs and diagnostics lifecycle

Source: `/Volumes/System (USB)/tmp/ide_tabs_fix_report.md`. Reported errors
(`unknown directive '#patch'`, `#slot is only available after #cwapp`) were caused
by a stale GUI binary plus independent lint rules. Fixes:

* **Compiler, both trees** (`compiler/src` and `third_party/wiz/src`): `lint.cpp`
  pre-selects the `#patch` target for the compile pass, tracks `patch_seen` so
  `#slot` after `#patch` is legal, and validates patch tokens with a new
  `preproc/patch-target` rule. New shared API
  `build_patched_cwiz(const std::string& src, const std::string& path,
  const std::vector<uint8_t>& base_rom, std::string& descriptor_json,
  std::vector<std::string>& notes, std::vector<std::string>& warnings)` in
  `build.hpp/.cpp`; `main_wizc.cpp` uses it and CLI output stays byte-identical
  (SHA `781cef02…614f`). Tests: `test_patch.cpp` (14 checks) + 5 new lint checks.
* **IDE GUI** (`src/Gui/Shell/Shell.{h,cpp}`, `src/Gui/WizToolchain.{h,cpp}`):
  `ClearBuildDiagnostics()` called at the start of every build path
  (`DoBuild`, `DoBuildLink`, `DoRopBuild`); `AppendDiagnostic()` de-duplicates rows,
  extracts `[rule]` into the Problems code column; Problems tab gained a Clear button;
  `NotifyBuildFinished(false)` calls `ResetBuildSummary()` so Wiz Output no longer
  shows a stale artifact after a failure; new `BuildMode::Patched` shown as
  "CWiz #patch (full ROM)"; `#patch` sources build through `build_patched_cwiz()`,
  write `<source>.patch.json` and report discovered regions in the Output tab.
* Rebuilt app: `/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app`
  (Dec 11 18:03) — **use this app, not the untouched `/Applications` copy**.

### 3.2 Golden hashes and test lifecycle

`wiztests` counts evolved with the work: 895 checks (key-test/ROP phase),
899 with 1 failure, 918 with 1 pre-existing failure (`keytest_exitfix.cwiz:36:
rom without int`), 921 with that same failure (allocator fix), 923 checks/0 failures
after the keymap/IDE work. The lone failure is explicitly documented as
pre-existing and unrelated. Golden fixtures were regenerated whenever emitted bytes
legitimately changed (see §2.4).

### 3.3 Builtin `ropPivot`, CY23D RAC model, two compiler trees

* `ropPivot` is registered as a public builtin in `cwiz.cpp:3051`
  (`{"ropPivot", {1, 1, "ropPivot(addr)", 1u << 0}}`) and implemented in `ex_builtin`
  (§2.5). This is how the app's OPTN‑3 hook emits the native pivot without a ROM byte patch.
* The new RAC model lives at `/Volumes/Code/Wiz/tools/rac-compiler/cy23d/`:
  `config.json` (`overflow_initial_sp = 0xE9D4`), `gadgets.txt` (218 converted lines),
  `labels.txt` (156 labels), `extensions.txt` (verbatim from `580vnx`), `disas.txt`
  (110,943-instruction RAC-format linear disassembly), `derive.py` (deterministic
  regeneration), `label_map.md`, `README.md`. SHA‑256 of generated files:
  `gadgets.txt eb21fad7…d20cf36`, `labels.txt c500f93f…7661e2f`,
  `disas.txt ab013c56…7990c4`.
* Compiler changes (primary tree `/Volumes/Code/Wiz/compiler/src`): `targets.hpp/.cpp`
  added `TARGET_CY23D` with `canonical("cy23d")`; `directives.cpp` accepts
  `cy23d`/`cy23dcwapp`; `main_wizc.cpp` added `--model` alias and gated the CWiz
  `#patch` probe for target-less ROP sources; `rop.cpp` added model helpers
  (`rop_db_model`, `rac_model_dir`, `rop_default_org`, `rop_default_launcher_base`,
  `rac_memcpy_wrapper`), `#org` default `0xE9D4`, launcher `0xD180`,
  wrapper `call 0A558`; `lint.cpp` maps `cy23d` to the ROP model.
* **Mirror tree synced:** `/Volumes/Code/CasioEmuMsvc-Mod/CasioEmuMsvc/third_party/wiz/src/`
  — `rop.cpp`, `targets.cpp`, `targets.hpp`, `directives.cpp`, `lint.cpp` are
  byte-identical to the primary tree (`cmp` verified); `main_wizc.cpp` does not exist
  in the mirror. The mirror had been stale (it still defined `TARGET_CWAPP_CWII`);
  copying removed that stale definition. `/Applications` was deliberately not touched.

---

## 4. ROP research and the real RAM chain

### 4.1 580 gadget conversion guide and full disassemblies

* `/Volumes/System (USB)/tmp/GADGET_CONVERSION_580_TO_CY23D.md` (131 KB, 219-row table,
  dated 2026‑12‑11, read-only). Sources: authoritative
  `/Applications/CasioEmuMsvc.app/Contents/Resources/wiz/tools/rac-compiler/580vnx/gadgets.txt`,
  580 ROM `7a164c65…e267`, CY ROM `229e3825…2beb`, disassembler
  `/Volumes/System (USB)/tmp/cwmac/disdrv` (`disdrv ROM 0xADDR BYTECOUNT`).
  Counts: **219 gadgets — 193 byte-identical in CY‑23D, 25 semantic equivalents,
  1 honest gap (`BL zero_KO`, no CY wrapper — omitted, not invented)**. Every row has
  real disassembly from both ROMs, semantics (clobbers/stack/memory/flags), CY
  address, confidence and usage notes; includes stack pivots and traps.
* Full disassemblies (evidence, read-only):
  `/Volumes/System (USB)/tmp/disas-580-full.txt` (115,283 lines) with
  `disas-580-readme.md`; `/Volumes/System (USB)/tmp/disas-cy23d-full.txt`
  (111,018 lines) with `disas-cy23d-readme.md`. Both use
  `/Volumes/Code/Wiz/firmware-re/fx580/tools/nxu16.py` (exact decoder generated from
  the emulator opcode table), cross-checked with `disdrv`. CY coverage proof: first
  address `0x00000`, last `0x3FFFE`, **0 gaps**, total exactly `0x40000`;
  109,461 instructions + 1,541 `[DATA]` words. `disdrv` and `nxu16.py` agree on bytes
  at 110,850 addresses; 244 bounded divergences are documented (§7 of the readme).
* 580→CY‑23D gadget map used in live work (from `cy_arrow_rop_report.md`): setlr
  `0x09FA8→0xB14E`, setsfr `0x0A0E0→0xB250`, pop xr0 `0x17B34→0x17FF6`,
  getkey `0x2F5EA→0x3D558`, cmp_ea `0x09C20→0xAD72`, memcpy wrapper
  `0x09450→0xA558`, `[er0]=er2,rt 0x139D8→0x13B2C`, buffer_clear `0x08C60→0x9D68`,
  line_print `0x08F80→0xA088`, render `0x0947E→0xA57A`, `sp=er14,pop er14` `0x20D60`
  and pop er14 `0x10742` unchanged, halt `0x33030→0x041E`.

### 4.2 580 launcher vs CY‑23D custom in-app pivot

Source: `/Volumes/System (USB)/tmp/CY23D_ROP_LAUNCH.md` (2026‑12‑11), with
`/Volumes/System (USB)/tmp/CY23D_ROP_COMPILER.md` and `ROP_IN_CWAPP.md` as context.

* The 580's 36-byte launcher at `0xD180` is a disguised nX vector table / nine
  4-byte ROP words: trigger `FD 24 30 30`, setlr `0x09FA8`, setsfr `0x0A0E0`,
  pop xr0 `0x17B34`, `dst 0xD730 / src 0xE9E0`, memcpy wrapper `BL 0x26FFA`,
  RAC length `FE 01`, copy gadget, `sp=er14,pop er14` `0x20D60`. Entry ritual:
  type a program at D180 and press **EXE**.
* RAC emits the same 36-byte shape for CY‑23D with converted words
  (`setlr 0xB14E`, `setsfr 0xB250`, `pop xr0 0x17FF6`, wrapper `0xA558`), but
  **code fetch at `0xD730` comes from ROM, not injected RAM** on CY‑23D
  (`read-code 0xD730` shows ROM bytes even after injection). The launcher address
  itself is ordinary firmware (`0D180: 00 70 CMP R0,#00`). So there is no executable
  Program-mode path on CY‑23D; a **native in-app pivot is mandatory**.
* No stock two-instruction pivot exists: `EA A1` (`MOV SP,ER14`) occurs 101 times
  in CY ROM but `EA A1 8E F2` occurs **0** times (same for `EA A1 1F FE`).
  The generated 8-byte core is `D4 0E E9 0F EA A1 8E F2` =
  `MOV R14,#D4; MOV R15,#E9; MOV SP,ER14; POP PC` → `SP=0xE9D4`, PC = first chain
  word. Optional `F7 EB` (`DI`) prefix needs a 10-byte cave.
* Integration: the parent's `executeROP()` hook (OPTN item 3) compiles to exactly
  8 bytes at ROM `0x135CA` (`blob_base 0x11784 + sym 0x1E46`, later
  `0x135D6` = `0x11784 + 0x1E52` after the builtin change); overwriting them with the
  stub gives a normal `BL f_executeROP` entry — no firmware hook, no `0xD180`, no EXE.
* Live pivot trace (CasioEmuMsvc, CY‑23D pid 62072, cave stub at `0xFC00`):
  step 3 `PC=0xFC06 SP=0xE9D4`; step 4 `PC=0x0B14E SP=0xE9D8` (first chain word);
  then `BL 0xB1FE (EI;RT)` → `LR=0xB152`, `POP PC` → `0x17FF6` with CSR=1,
  `POP XR0` → `ER0=0xE600, ER2=0x1234`, reaching `ST ER2,[ER0]` at `0x13B2C`.
* `ROP_IN_CWAPP.md` documents the equivalent 580 mechanism: firmware hook at
  `0x25E1E` → trampoline `0x30E40` → `_APP` (saves firmware stack at `E5D3/E5D4`,
  sets cwapp `SP=0xDBCE`, `DI`) → `main`; chain at `E9D4–ED89`; pivot `E0 0E E9 0F
  EA A1 8E F2`; `setlr` leaves `LR=0x9FAC` as a reusable `POP PC`; terminators
  `brk @ 0x33030` or `__cwapp_return` chain word `18 15 03 00`. `wizrun`'s `wiz::U8`
  lacks `POP XRn` (`2E F0`) and `PUSH QR8`, so full text chains stop in the
  simulator — a simulator gap, not a hardware failure.

### 4.3 RAC compiler produced real CY‑23D chains (compiled/disassembly-verified)

`/Volumes/System (USB)/tmp/CY23D_ROP_COMPILER.md`: a minimal `#rop` source compiled
`wizc → .rsc → rac.py cy23d` produced a **260-byte payload at `0xE9D4` and a 10-byte
launcher at `0xD180`**; a common launcher produced **272 bytes @ E9D4 / 36 bytes @
D180** with `call 0A558`. Launcher evidence: CY ROM `0xDBE6` is `11 90 80 D1 ST
R0,D180` — the same instruction at the same address as 580 firmware. Every chain
word was disassembled with `disdrv` and matched the guide. Honest limit: delivery/
overflow on real hardware and runtime screen output were **not** proven here; that
claim is made only for the RAM chain in §4.4.

### 4.4 Verified "hi world" RAM chain at `E9D4`

Sources: `/Volumes/System (USB)/tmp/CY23D_RAM_CHAIN.md` and the identical archived
`/Volumes/System (USB)/CY23D_MODDED/CY23D_ROM_CHAIN.md`. **Status: VERIFIED LIVE
(screenshot + PC/SP trace), 2026‑12‑12.** No ROM under `/Applications` or
`/Volumes/Code` was modified; the hex-editor source and compiler were left
unchanged. All addresses checked with `disdrv` against `/Volumes/System (USB)/tmp/hexpatch-final.bin`
(SHA `a750533f…393297`).

Word format (from emulator `CPUControl.cpp`): in `MM_LARGE`, `POP PC` consumes
**4 bytes** `[pc_lo, pc_hi, bank, 0]`; `POP ER0` consumes only 2. The 30 bytes staged
at `0xE9D4`:

```
4e b1 00 00  88 46 01 00  e4 1d 01 00  f4 e9 00 00
00 00 4e b1  00 00 c0 46  01 00 ee b4  00 00
```

String at `0xE9F4`: `68 69 20 77 6f 72 6c 64 00 00` = `"hi world\0"`.

| RAM | Bytes | Target | Meaning |
|---|---|---|---|
| `E9D4` | `4e b1 00 00` | `0x0B14E` `setlr` | `BL 0x0B1FE (EI;RT)`; `POP PC` at `0x0B152` establishes reusable `LR=0xB152, LCSR=0` |
| `E9D8` | `88 46 01 00` | `0x14688` `__clear` | zeroes 256-byte shadow buffer SB2 at `0xDDD3`; `RT` → `0xB152` |
| `E9DC` | `e4 1d 01 00` | `0x11DE4` `f_text` | bank-1 app text renderer; **arg order `(s,y,x)`**, `POP PC` return |
| `E9E0/E2/E4` | `f4 e9` / `00 00` / `00 00` | data | `s=0xE9F4` (RAM path, high byte ≥ `0xD0`), `y=0`, `x=0` |
| `E9E6` | `4e b1 00 00` | `0x0B14E` `setlr` again | `f_text→f_glyph→BL __pixel` leaves `LR` at `0x11DB2`; re-set before `__render` |
| `E9EA` | `c0 46 01 00` | `0x146C0` `__render` | copies SB2 `0xDDD3` → LCD `0xF800`; `RT` → restored `LR` |
| `E9EE` | `ee b4 00 00` | `0x0B4EE` loop | `FF CE B $0B4EE` — genuine `while(1)`, never pops again |

Pivot: the unmodified patched app's `f_executeROP` at `0x1368E`, bytes at
`0x13758: 05 FE MOV ER14,ER0` / `0x1375A: EA A1 MOV SP,ER14` / `0x1375C: 8E F2 POP PC`.
Launcher is the real OPTN‑item‑3 handler: reads `injectMode` at `0xD25C`, `injAddr`
at `0xD25E`, calls `f_ropChainValid(base)`, pivots (`0x136BC → 0x136C2 → 0x1374C`).

PC/SP trace (model dir `/Volumes/System (USB)/tmp/rop-chain-agent`, pid 31656;
earlier pid 25220 reproduced identically):

| Step | BP hit | PC | SP | LR |
|---|---|---|---|---|
| pivot | `0x1375C` | `0x1375C` | `0xE9D4` | `0x13604` |
| 1 | `0xB152` | `0xB152` | `0xE9D8` | `0xB152` |
| 2 | `0x14688` | `0x14688` | `0xE9DC` | `0xB152` |
| 3 | `0x11DE4` | `0x11DE4` | `0xE9E0` | `0xB152` |
| 4 | `0x146C0` | `0x146C0` | `0xE9EE` | `0xB152` |
| 5 | `0xB4EE` | `0xB4EE` | `0xE9F2` | `0xB152` |

Loop stability sampled three times: `PC 0xb4ee SP 0xe9f2 paused False running True`.
Read-breakpoint hits confirm the words came from RAM
(`E9D4:2, E9D8:3, E9DC:3, E9E0:3, E9E2:2, E9E4:2, E9E6:1, E9EA:1, E9EE:1`).
Screenshots: `/Volumes/System (USB)/tmp/CY23D_hi_world_final.png` (pid 25220),
`CY23D_hi_world_replay.png` (pid 31656) and LCD crops — both show a clean LCD with
`hi world` on the first row.

Why the earlier `E9D4` attempt failed (documented honestly): wrong function and
argument order (`f_print_ram` pops `(x,y,s)` as three 2-byte values, but four-byte
words were supplied so `s=0`); direct `f_print_ram` entry pushed LR twice and
clobbered the next chain word at `A+10`; `f_text`/`f_glyph` clobber LR so `setlr`
must be repeated; `0x041E` is not `while(1)` (real self-branch at `0x0B4EE`); no
`__clear` was called.

Blockers/caveats: launcher state (`injectMode`, `injAddr`) was written with the
debugger rather than typed through the UI, and a fresh CPU was pointed at
`f_optnMenu` because the freshly booted mode menu rendered blank icons — but chain
entry was the app's own OPTN‑3 `executeROP() → ropChainValid() → runtime pivot`
triggered by a real key press. Sessions 25220/28340 exited unexpectedly during
screenshot work; the result was reproduced from scratch in pid 31656. Only the
primary LCD plane `0xF800` was verified.

---

## 5. Workspace / disk

From `/Volumes/System (USB)/WORK_SUMMARY.md` (§ Workspace / disk):

* New APFS volume **`System (USB)`** created in container `disk3` — 242 GB free,
  **no partition resize**. Mount path `/Volumes/System (USB)`.
* All project temp artifacts moved from `/tmp` to `/Volumes/System (USB)/tmp`;
  non-project files (`.sentry`, `.wine`, download caches, etc.) were restored to `/tmp`.
* `/Applications/Open Note.app` symlink added; all 22 apps under
  `/Volumes/Code/applications` already had symlinks.
* The rebuilt emulator and `casioctl` in `/Volumes/Code/CasioEmuMsvc-Mod/build/`
  are the actively used tools; `/Applications/CasioEmuMsvc.app` is kept as the
  untouched baseline.

Archive `/Volumes/System (USB)/CY23D_MODDED/`:

| File | Role / SHA‑256 |
|---|---|
| `rom_hex_editor.bin` | CY‑23D ROM, 4-row Hex Editor + ROP launch — `a750533f93d68100f36486f5a5745f11cc79fae830db9120f75956a801393297` (same as `/Volumes/System (USB)/tmp/hexpatch-final.bin`) |
| `rom_keytest.bin` | CY‑23D ROM with KeyTest on slot 2 — `74c3d962ddad0cf7ab049d5773a7a0a6f5b0d6b63e3db7633e486afe62c73c9f` |
| `hex_editor_580_patch.cwiz`, `keytest_exitfix.cwiz` | canonical sources (hex editor is byte-identical to `/Volumes/Code/Wiz/examples/cwapplink/hex_editor_580_patch.cwiz`) |
| `CY23D_ROM_CHAIN.md` | verified RAM ROP chain evidence (same as `tmp/CY23D_RAM_CHAIN.md`) |
| `hexpatch-final.patch.json` | discovered patch descriptor (§2.1) |
| `config.bin`, `interface.png` | CY‑23D model files |

Top-level reports in `/Volumes/System (USB)/`: `WORK_SUMMARY.md`, `KEYMAP_RETURN.md`,
`menu-states.txt`. Report inventory under `/Volumes/System (USB)/tmp/` is listed in
Appendix A.

Environment note: `/Volumes/Shared` currently reports `Input/output error` on `ls`;
it is not used by this work.

---

## 6. IN PROGRESS — fx‑92B Secondaire workstreams

**Status: work in progress. Nothing in this section is claimed complete.**
The requested `DEV92B_*.md` reports under `/Volumes/System (USB)/tmp/` were checked
and **none exist**; the closest evidence is the source/model directories below plus
the Algorithm-port reports listed at the end of this section.

### 6.1 Porting Hex Editor / KeyTest to fx‑92B Secondaire

Working sources (both flat `#for 880` CWII images, built with
`wizc --target 880`):

* `/Volumes/Code/Wiz/examples/dev92b/hex_editor_92b_dev.cwiz` (+ `.asm`, `.bin`) —
  DEV fork of the CY‑23D `hex_editor_580_patch.cwiz`. Because CWII is
  `hw_class_wiz_ii` / ML620909 nX‑U8/100, none of the `#patch cwreloc1` / `#slot 2` /
  nX‑U16 ROP pivot machinery applies; it is a plain program image with a U8-safe
  feature set. It keeps the 4-row hex table, injection mode, jump, inverse-video
  selection and clean-exit pattern, using CWII scan codes and `print()` (text in the
  same segment as code).
* `/Volumes/Code/Wiz/examples/dev92b/keytest_92b_dev.cwiz` (+ `.asm`, `.bin`) —
  DEV fork of `keytest_exitfix.cwiz`; shows the raw `key()` scan code in hex and
  exits cleanly by returning from `main()` on **HOME code 48** (`0x30`, `K_HOME`).

**Key mapping actually implemented** (`hex_editor_92b_dev.cwiz:233–266`):

```
A=x 0x3B(59)   B=frac 0x33(51)  C=sqrt 0x2B(43)  D=x^t 0x23(35)
E=x^2 0x1B(27) F=;  0x13(19)    numeric keys shared with CW map
UP=32 (CW RIGHT), DOWN=34, LEFT=41, RIGHT=25 (CW INTEGRAL)
AC=29 (CW x^n), EXE=15, DEL=37, OPTN/SETTINGS=57, MENU/HOME=48
```

These differ from the CY‑23D CW map and come from `compiler/src/wiz.cpp`
`KEY_CONSTS` and `docs/API.md` ("880 / cwii"). The source explicitly notes the
CY‑23D launcher's `ropPivot()` is nX‑U16-only and therefore not used here.

### 6.2 Startup `B1E0..B551` erase patch and CWII ROM / poweroff tool

Working directory `/Volumes/System (USB)/tmp/dev92b/` contains:

* `92b-original.bin` (stock ROM copy), `analyze.py`, `near.py`, `probe_kbd.py`,
  `scan_images.py`, `find_sleep_xrefs.py`, `rom_full_disas.txt`,
  `92b-keys-zoom.png`, `keytest-boot.png`, and per-app model dirs
  `hexeditor-model/` and `keytest-model/` (each with `rom.bin`, `config.bin`,
  `config.json`, `interface.png`, `ram.dmp`).
* `find_sleep_xrefs.py` searches for branches/calls to `SLEEP = 0x6170` ("found by
  site's exact `sleep` signature") and disassembles contexts using
  `/Volumes/Code/Wiz/firmware-re/fx580/tools/nxu16.py`. `analyze.py` locates CWII
  firmware signatures published at `t.20142022.xyz/main.js` (cw2kbd by
  telecomadm1145), including `sleep` and an `exit` signature
  `ea a1 2e f4 3e f8 8e f2`, and computes the site CWII checksum over
  `[0,0xfc00)` and `[0x10000,0x5fff6)` with the desired sum at `0x5fff6`.
* The `B1E0..B551` range corresponds to the fx‑92B "Algorithm mode program" RAM:
  `0xB1CE..0xB552` (900 bytes) per
  `/Volumes/System (USB)/tmp/cwmac/PORTING_STRATEGY.md` §1.2 (from `Models.h:224–225`).
  The startup erase patch (clearing that range at startup so the ported editor /
  key test get a clean state) is part of the in-progress port; **no report
  documents it as verified** — do not claim completion.
* A CWII ROM/poweroff-tool effort is represented by the sleep/xref analysis above;
  it is exploratory read-only research at this point. **No verified poweroff tool
  report exists.**

### 6.3 Related (separate, also incomplete) 92B→880 Algorithm-mode port

This is context, not the Hex Editor/KeyTest port:

* `/Volumes/System (USB)/tmp/cwmac/PORTING_STRATEGY.md` — evidence-based methodology:
  Algorithm mode ID `0x0E`, handler `0x42CDE..0x42E8E`, key tables `0x38DC`/`0x52AE`,
  far-pointer table `0x5800`, RAM flags `BDFA/BDFB/BDFC`; recommends plain
  `fx-880BTG` (hybrid approach) over `fx-880BTG PLUS`. Defines *hackstring* as a
  100-keystroke overflow payload writing RAM at `0x8154 + index`, with independent
  corroboration in `CasioC-master/.../libcompiler.py`.
* `/Volumes/System (USB)/tmp/algo-port-src/REPORT.md` — literal relocation
  (`tools/port42.py`): 689 functions, 202 byte-identical helpers reused, 5,459
  branch targets rewritten, 0 unmapped; payload `literal42_payload.bin` 1699 B at
  `0x55000..0x556A2`; hooks at `0x54C30`, `0xE3F4`, `0x394CC`. UI not observed under
  real menu launch; no verified key response.
* `/Volumes/System (USB)/tmp/algo-port-model/PORT42_FINDINGS.md` — fixed odd-alignment
  bug (core length `0x1B2`, not `0x1B1`); corrected transitive closure from
  `0xBBF8`/`0x2B276`/`0x42CDE`: **864 functions, 0x1C4F2 bytes, 485 unmapped helpers
  needing 0x1315E bytes — a ~40 KB deficit against the 0x9180-byte cave**. Space is
  the hard blocker. `0x42CDE` is a per-key handler, not a UI loop; hooking two
  `L R0,91A1` sites does not reproduce the fx‑92B dispatcher.
* `/Volumes/System (USB)/tmp/FINAL_STATUS.md` §2 — honest "NOT COMPLETE" summary:
  real Algorithm block selector was rendered once with forced PC
  (`/tmp/algo-pre-forced-z.png`) but is not reproducible from the current ROM, does
  not persist under real menu navigation, has no verified key response or MENU exit,
  and depends on a locally modified emulator (`ROMWindow.cpp` resized to `0x70000`).
  Definitive finding: injecting literal `"Dice Roll\0"` into the ER2 draw buffer at
  the `0x69EF8` breakpoint makes the 880 render "Dice Roll" perfectly — the draw
  patch (`BL 0x45A32`), font and render path are correct; the only remaining defect
  is that the relocated resolver leaves the buffer empty.

**Bottom line for §6:** the 92B DEV forks and analysis tooling exist and are being
iterated; the requested `DEV92B_*.md` reports are absent; poweroff-tool and erase-patch
work has no verification report. Treat all of §6 as in progress.

---

## 7. Constraints and principles (honoured throughout)

1. **No ROM text patches in the final Hex Editor solution.** The final CY‑23D build
   is generated by `#patch cwreloc1`; no hand-written string-byte patches are used
   (`final_all_deliverables.md:3–5`). Earlier ROM customization experiments
   (`0x5E5E` "Complex"→"KeyTest", `0x12C` "Engineer Symbol"→"Test 1", glyph bytes
   `0x78A9`/`0x8E85`) are documented as research/customization, not part of the
   final Hex Editor solution.
2. **No modifications to ROMs under `/Applications`.** Repeatedly stated in the
   reports (`CY23D_ROP_COMPILER.md`, `CY23D_ROP_LAUNCH.md`, `ROP_IN_CWAPP.md`,
   `final_all_deliverables.md`, `keyboard_final_report.md`). Modified ROM images
   were always written under `/Volumes/System (USB)/tmp/` or a **copied** model dir;
   `/Applications/CasioEmuMsvc.app` is retained as the untouched 580 baseline (only
   a symlink `Open Note.app` was added there per the workspace work).
3. **No hardcoded ROM addresses in discovery code.** Generalized discovery lives in
   `cwx_find.cpp/.hpp`; every patch descriptor address is discovered at build time
   and recorded in `<source>.patch.json` (`main_wizc.cpp:37–44`).
4. **Both compiler trees kept in sync.** Primary `/Volumes/Code/Wiz/compiler/src`
   and mirror `/Volumes/Code/CasioEmuMsvc-Mod/CasioEmuMsvc/third_party/wiz/src`
   (`cmp`-verified for `rop.cpp`, `targets.cpp/.hpp`, `directives.cpp`, `lint.cpp`,
   plus `cwiz.cpp`, `build.*`, `runtime.asm`, `cpre.*`, `cwlink.*`, `main_patch_menu.cpp`,
   `patch.cpp` for the IDE/#patch work). `/Applications` was deliberately not touched.
5. **Evidence-first.** Every gadget claim is backed by `disdrv` disassembly; every
   live claim by PC/SP traces, screenshots, RAM reads or golden hashes; failed
   approaches are documented as reverted; simulator gaps (`wizrun` missing
   `POP XRn`/`PUSH QR8`), session instabilities and unverified paths are stated
   openly rather than omitted ("honest blockers" sections in all ROP reports).
6. **Documentation-only for this deliverable.** This master history modifies no
   source, no ROM and no compiler file.

---

## Appendix A — report inventory (paths)

All under `/Volumes/System (USB)/tmp/` unless noted:

* Keyboard / parity: `keyboard_adapt_research.md`, `keyboard_final_state.md`,
  `keyboard_final_report.md`, `FINAL_STATUS.md`, `glitch_fix_report.md`,
  `ram_clear_disable_final.md`; plus `/Volumes/System (USB)/KEYMAP_RETURN.md`,
  `/Volumes/System (USB)/menu-states.txt`.
* Menu/exit and app builds: `cy23d_clear_text_final.md`, `cy23d_keytest_final.md`,
  `cy23d_keytest_menu2.md`, `cy23d_menu2_final_report.md`, `menu2_verified_final.md`,
  `menu2_exit_verified.md`, `menu2_exit_on_final.md`, `menu2_menu_exit_fix.md`,
  `menu2_no_hang_final.md`, `menu_exit_both_apps_final.md`, `final_goal_report.md`,
  `final_goal_verified.md`, `final_state_report.md`, `keytest_video_analysis.md`.
* Hex Editor / compiler / IDE: `final_all_deliverables.md`, `INJECTION_MODE_REPORT.md`,
  `allocator_fix_report.md`, `ide_tabs_fix_report.md`, `optn_customization_research.md`,
  `research_final_report.md`; plus `/Volumes/System (USB)/WORK_SUMMARY.md`.
* ROP research: `ROP_IN_CWAPP.md`, `cy_arrow_rop_report.md`,
  `CY23D_ROP_LAUNCH.md`, `CY23D_ROP_COMPILER.md`,
  `GADGET_CONVERSION_580_TO_CY23D.md`, `disas-580-readme.md`,
  `disas-cy23d-readme.md`, `CY23D_RAM_CHAIN.md` (also in the archive).
* 92B / CWII: `cwmac/PORTING_STRATEGY.md`, `algo-port-src/REPORT.md`,
  `algo-port-model/PORT42_FINDINGS.md`, `FINAL_STATUS.md`;
  sources in `/Volumes/Code/Wiz/examples/dev92b/` and analysis scripts in
  `/Volumes/System (USB)/tmp/dev92b/`.
* Archive reports: `/Volumes/System (USB)/CY23D_MODDED/CY23D_ROM_CHAIN.md`,
  `/Volumes/System (USB)/CY23D_MODDED/README.md`.

## Appendix B — exact source/artifact paths

```
/Volumes/Code/Wiz/compiler/src/                  (primary compiler: cwiz.cpp, cwlink.cpp,
                                                  build.cpp/.hpp, cpre.cpp/.hpp, directives.cpp/.hpp,
                                                  lint.cpp, patch.cpp, main_patch_menu.cpp,
                                                  main_wizc.cpp, rop.cpp, rop_data.hpp,
                                                  targets.cpp/.hpp, wiz.cpp, cwx_find.cpp/.hpp,
                                                  nxu16_ops.hpp)
/Volumes/Code/CasioEmuMsvc-Mod/CasioEmuMsvc/third_party/wiz/src/   (synced mirror)
/Volumes/Code/Wiz/compiler/runtime.asm           (both runtime.asm copies synced)
/Volumes/Code/Wiz/examples/cwapplink/            (hex_editor_580_patch.cwiz, keytest_exitfix.cwiz,
                                                  proj.cwapplink)
/Volumes/Code/Wiz/tools/rac-compiler/cy23d/      (config.json, gadgets.txt, labels.txt,
                                                  extensions.txt, disas.txt, derive.py,
                                                  label_map.md, README.md)
/Volumes/Code/Wiz/examples/dev92b/               (hex_editor_92b_dev.*, keytest_92b_dev.*)
/Volumes/System (USB)/tmp/dev92b/                (analyze.py, find_sleep_xrefs.py, model dirs)
/Volumes/System (USB)/tmp/hexpatch-final.bin     (current verified CY-23D hex-editor ROM)
/Volumes/System (USB)/CY23D_MODDED/              (archive of ROMs, sources, descriptor, chain doc)
/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl
/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app
/Volumes/System (USB)/tmp/cwmac/disdrv           (device disassembler: disdrv ROM 0xADDR BYTECOUNT)
```

## Appendix B-addendum — later fx‑92B work (same session)

After §6 was written, the 92B workstreams completed and were re-verified:

* `DEV92B_PORT.md` — Hex Editor / KeyTest DEV forks under
  `/Volumes/Code/Wiz/examples/dev92b/`, A=x `0x3B`, B=frac `0x33`, C=sqrt `0x2B`,
  D=x^t `0x23`, E=x² `0x1B`, F=; `0x13`, live-boot checks.
* `DEV92B_ERASE_PATCH.md` — startup erase of `0xB1E0..0xB551` disabled in a copy;
  patched ROM `…/tmp/dev92b/rom_no_b1e0_erase.bin`.
* `DEV92B_POWER_OFF_TOOL.md` — `tools/cwii_rom_tool.py`, CWII power-off image.
* `DEV92B_KEYMAP.md` — all 47 physical keys pressed in a live keytest; every
  `key()` code recorded (contact sheet `…/tmp/dev92b/keymap/keymap-sheet.png`).
* **LCD row fix:** CWII reserves VRAM row 0 for firmware status icons; both DEV
  sources now add an 8px `ROW0` offset via `print_ram()` and raw row writes, so
  the top text line is no longer cropped (verified live).
* **Hold-repeat:** left/right/up/down auto-repeat while held, always in injection
  mode and in normal mode when OPTN item 5 (`Hold: ON/OFF`) is enabled. Implemented
  in both `hex_editor_92b_dev.cwiz` and `hex_editor_580_patch.cwiz` via a shared
  `isNavKey()`/`navHoldAction()` pair and a 200 ms initial / 50 ms repeat counter.
  `ticks()` was tried first but hangs in `__tm0_read` on this CWII emulator, so
  loop-count timing was retained (correct on real hardware; the control channel
  renders slowly, so emulator holds need several seconds to show repeats).
* **ROM project folder:** `/Volumes/System (USB)/FX92B_MODDED/`, parallel to
  `CY23D_MODDED/`, holds the 92B hex-editor ROM, keytest ROM, no-clear ROM,
  sources, model files and reports.

## Appendix C — known evidence gaps

* No `cwx_analyzer.py` on disk; the generalized discovery is `cwx_find.cpp/.hpp`.
* `DEV92B_*.md` reports now exist (see addendum); earlier §6 was written before
  they landed and remains an accurate record of the in-progress state at that time.
* The CY‑23D "hi world" chain used debugger-written launcher state and a reset PC
  rather than UI-typed injection state (documented caveat in `CY23D_RAM_CHAIN.md`).
* Full ROP text chains cannot be observed in `wizrun` (`POP XRn`/`PUSH QR8` missing);
  this is a simulator limitation, not a hardware result.
* The 92B Algorithm port has a ~40 KB space deficit and no verified UI/key/MENU exit;
  do not claim it complete.

## Appendix D — 2026-12-13: menu exit, universal ROP, editor revamp

### fx-92B exit to native menu (SOLVED, hybrid ROM)
A plain flat `#for 880` program **is** the whole `rom.bin`, so it cannot return
to a firmware menu: `return` lands in `__wiz_halt` (`B 0x1DC`) and the old
source drew "Bye" itself. `exit()`/`preserve()` are cwapp-only; `reset()` emits
a 580 stub. The working solution is a `cwmode --model 880` hybrid ROM: overlay
the program at `0x0006`, install it as mode E1, and patch `__wiz_halt` to
`B 0x34AF2` (instruction after the dispatcher's `BL entry`), which resumes the
firmware and repaints the native menu. Both DEV sources were patched to drop
"Bye"; `examples/dev92b/build_hybrid_92b.sh` builds `*.hybrid.bin`. Live proof:
`/Volumes/System (USB)/tmp/dev92b/exit_work/*-lcd.png` and a fresh boot capture
`/Volumes/System (USB)/tmp/exit-verify/boot-z.png`. Report:
`DEV92B_EXIT_TO_MENU.md`.

### Universal ROP compiler and 92B model
- `compiler/src/rop_model.hpp` (new): generic model-descriptor registry that
  discovers `tools/rac-compiler/*/config.json`, overlays `gadgets.txt`/
  `labels.txt`, derives `#org`, launcher base, memcpy wrapper, `exec_main`,
  and translates the canonical 880 launcher by byte signature from `disas.txt`.
  580/880 output is byte-identical; 954 checks / 0 failures.
- `wizc` CLI now accepts any registered `--target` id (`--target fx92b` tested).
- `tools/rac-compiler/fx92b/`: 77/84 gadgets and 53/54 labels translated from
  880btg by signature; launcher pivot `0x275C0 → 0x22856` proven by a unique
  12-byte signature; `hiworld.rsc` statically verified. Live delivery of the
  `FD 26` token remains unresolved (documented). Report: `DEV92B_ROP.md`.

### CasioEmuMsvc model chooser and editors
- New `Gui/ModelCatalog.cpp/.h`: data-driven unified model inventory (emulator
  models + RAC/ROP models), ROP badges, hardware tags, deterministic sort,
  search, and lookup API. Shell chooser revamped. Report:
  `CASIO_MODEL_CHOOSER_REVAMP.md`.
- `WizToolchain.cpp/.h` file-editor UX revamped; new dedicated `.rsc` IDE
  (`RscEditor.cpp/.h` + `WizEditorPanel.hpp`) with RAC model selector, syntax,
  compile, chain/launcher preview and diagnostics; registered in `Editors.cpp`.
  Report: `WIZ_EDITOR_RSC_REVAMP.md`.
- Full CasioEmuMsvc GUI build verified after restoring 8 plugin files that my
  earlier rebase conflict resolution had accidentally truncated.

## Appendix E — fx-880BTG PLUS port and hybrid removal (2026-12-13)

### New target and model
- `cwapp_880plus` target: ML620909 / nX-U16/100 (`u16_mode: true` on FY‑523A),
  signature-derived RAM/flash layout (`_APP 0x5C81A`, `__cwapp_return 0x5D490`,
  mode table `0x655E`, string table `0x6938`, idle `0x731C`). Live HOME→native-menu
  proof with breakpoint trace in `DEV880PLUS_CWAPP.md`.
- `880btgplus` RAC model: 83/84 gadgets, 53/54 labels translated from 880btg by
  signature; canonical pivot `0x275C0 → 0x2915E`; 136/136 static verifications.
- Full 47-key sweep on 880PLUS: `dev880plus/keymap/keymap-sheet.png`.

### Hex editor changes
- Three real menu keys: SETTINGS (OPTN), CATALOG (O — disabled), TOOLS (P).
  TOOLS: Jump / Injection / Execute ROP; EXIT removed (HOME handles it).
- DEL erases pending nibble and works in the `Where?` jump entry.
- `RETURN: back` replaces `AC: back`; menu titles removed.
- Approved icon/label: `AD 20 / B9 A7` 6×8 icon with no added border (the line
  came from `prepare_mode_icon`'s stock decoration, disabled for CWII cwapps),
  CW Text `Hex Editor` label with pair-specific gaps; sidecar `<source>.label.png`
  support added to cwapplink.

### Destructive hybrid removed
The 880PLUS hybrid overlay (flat program at 0x6) clobbered firmware data: garbled
icons and built-in modes stopped opening. It was removed from the repo (`adf5dae`)
and must not be used. The cwapp path (app in free flash, firmware untouched) is
the only correct approach; work is in progress to fix the full hex editor cwapp
halting at `B $` instead of showing its UI.

### Five parallel workstreams (in progress at this writing)
1. CWII cwapp runtime/template fix for the `B $` halt (compiler build/cwlink/runtime).
2. Independent read-only root-cause trace (breakpoint evidence).
3. `#cwapp` directive change (after `#for 880`/`#for cwii`), drop `#cwapp_cwii`.
4. 92B cwapp verification harness.
5. 880PLUS cwapp verification harness.
Parent handles integration, vendored sync, GUI rebuild and pushes.
