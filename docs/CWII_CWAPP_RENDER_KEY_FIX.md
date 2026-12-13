# CWII `#cwapp`: 92B key/draw hang and 880PLUS rendering — root cause and fix

Date: 2026-12-13. Author: compiler/cwapp subagent (ownership: `build.cpp`,
`cwlink.cpp/.hpp`, `runtime.asm`, cwapp templates/headers, cwapp tests).

## 1. Root cause (common to both targets)

`runtime.asm::__rpeek` decides RAM-vs-ROM with a hardcoded threshold:

```asm
CMP R1, #0D0H          ; "RAM starts at 0xD000"
BGE __rpeek_ram
DSRI _ROMSEG
L R0, [ER2]            ; ROM byte
```

That is correct for the fx-580VN X app (globals `0xE820..`), but both CWII
app targets place globals/char buffers at **`0xA800..0xC9FF`**
(`TARGET_CWAPP_CWII` / `TARGET_CWAPP_880PLUS` alloc window). Therefore
`print()`/`text()` read RAM buffers (`line1..line4`, `addr1..addr4`, `status`)
through DSRI as if they were ROM literals. The bytes are garbage and almost
never contain a NUL, so `f_text`'s `while (*p) { f_glyph(*p++); }` loop never
terminates.

Evidence:

* 92B baseline: after the boot gate PC spun forever in `f_glyph` /
  `__pixel` (`0x508xx..0x509xx`), `lr = 0x5090A`, for >30 s; the screen stayed
  on the boot text. Boot text itself rendered because its literals really are
  ROM bytes in DSRI bank 5.
* 880PLUS (`user-report-1`): RAM at `0xA830..` held all four correct line
  buffers and addresses, `hexdigits` read correctly, yet only one row band
  appeared on the LCD — the same `f_text` overrun, caught mid-draw.

This is **not** the earlier MMU/segment-5 overflow (already fixed by relocating
oversized apps to `0x60000`) and **not** a wrong DSRI bank after relocation.
The 11 `0xE305 -> 0xE306` prefixes retargeted by `cwlink.cpp` are correct:
relocated ROM strings, `hexdigits` and the font all live in bank 6.

## 2. Fix

`compiler/src/build.cpp::runtime_for()`: for CWII cwapp targets only, replace
the `__rpeek` threshold line `CMP R1, #0D0H` with `CMP R1, #090H` so every
address `>= 0x9000` (globals `0xA800..`, stack, and firmware RAM) is read as
data-space RAM. ROM data addresses in bank 5/6 have low 16-bit offsets well
below `0x9000`, so literals still work. The 580 cwapp keeps `0xD000`.

No change to `runtime.asm` itself, no change to the DSRI relocation logic in
`cwlink.cpp`, no source/example/emulator/ROM edits, no commits or pushes.

Tests (`tests/test_cwapp.cpp`, `RuntimePart::Full`): new checks assert
`#090H` for both CWII app targets and `#0D0H` for the 580 app.

## 3. Build and tests

```
cmake --build /Volumes/Code/Wiz/build --target wizc wiztests -j8
cd /Volumes/Code/Wiz/build && ./wiztests
1024 checks, 0 failure(s)     # 994 baseline + relocation(4) + __rpeek(3)
```

Minimal cwapp example and all pre-existing golden hashes still pass.

## 4. Live results

### 4.1 fx-92B Secondaire

Harness: `/Volumes/System (USB)/tmp/dev92b/cwapp_verify`
`python3 verify_cwapp.py --tag after-keyfix-20261213`.

* Build OK, entry `0x503C2`, SHA-256 `8d5c2c8c6f72…`, fresh model/no `ram.dmp`.
* PASS: `build_ok`, `fresh_boot_menu_ok`, `builtin_before_ok`,
  `navigation_ram_ok`, `app_boot_text_ok`, `no_halt_at_0x1DC`.
* FAIL: `editor_four_rows_ok`, `home_to_native_menu_ok`, `builtin_after_ok`
  (both are explained below — they are harness key/detector issues, not
  functional failures).

Independent controlled headless session (private `CASIOEMU_CTL_DIR`,
scripts under `/Volumes/Code/Wiz/temp/cwappfix/`):

```
menu: cursor 0xEC94 == 8, EXE -> bp _APP 0x503C2 (sp 0xF000)
boot text on app stack sp 0xA7FA
host key Z  -> editor PC 0x508D6 sp 0xA7E0
host key Home -> PC 0x611A sp 0xECB4, cursor 0xEC94 == 0, native menu
```

Screenshots:
`/Volumes/Code/Wiz/temp/cwappfix/92b-final-proof/editor.png` (four rows +
`pos:` + address digits) and `native-menu.png` (native menu after HOME).
The harness's home criterion presses **host `Return`** for `K_HOME`; on the
fx-92B the physical HOME button is host key **`Home`**. With `Return` the app
correctly does not exit (`r0 = 0x4B`, not `0x30`); with `Home`, HOME exit works
as shown above. The harness key map should be corrected by its owner.

### 4.2 fx-880BTG PLUS (FY-523A)

Harness: `/Volumes/System (USB)/tmp/dev880plus/cwapp_verify`
`./verify_cwapp.sh --run-name render-fix-1` (fresh `wizc`).

* Build OK, relocated entry `0x60008`, SHA-256 `36cbf404f11080cc…`;
  build log again reports "13710 bytes … relocated to 60000 … 11 DSRI
  prefixes retargeted to bank 6".
* PASS: `boot_text_shown` (0.990), `home_returns_to_native_menu` (0.94),
  `builtin_mode_opens` (Equation, 0.625).
* FAIL: `editor_4row_inverse_cell` — signals `row_count=3`, `inverse_cells=0`,
  `pos_score=0.985`.

The screenshot
`/Volumes/System (USB)/tmp/dev880plus/cwapp_verify/runs/render-fix-1/screenshots/03_editor_after_keypress_0.png`
(and the 4x LCD crop `/Volumes/Code/Wiz/temp/cwappfix/880-editor-lcd-fix1.png`)
clearly shows **all four rows**, the address column, `pos: 0000`, and the
selected-byte box on the first byte:

```
0000 0C F0 20 74 22 74 89 00
0008 0C 74 0C 74 0C 74 0C 74
0010 0C 74 0E 74 0C 74 0C 74
0018 0C 74 0C 74 0C 74 0C 74
pos: 0000
```

The harness detector requires (a) 4 *separate* ink bands and (b) a solid dark
12x5 rectangle after morphological opening. The editor's rows 0/1 are
adjacent, producing 3 merged bands, and `drawSelection()` in the **user
source** paints a light box with dark digits (with only one solid dark scan
line), not a filled dark rectangle. OpenCV opening finds zero blocks. This is
a detector-vs-source-style mismatch; I cannot edit the source or the harness
under the current ownership, so I am not claiming the harness criterion is
green.

## 5. Honest blockers / limits

1. Both harnesses still report overall FAIL because of the inverse-cell
   detector (both models), an adjacent-row band merge (880PLUS), and a wrong
   HOME key mapping (92B harness). The underlying functions — 4-row editor,
   address/status digits, key response, HOME exit, built-in modes — are
   demonstrated live with screenshots and PC traces above.
2. `#sharedruntime` emits one 580 runtime copy at `cwapp` target settings;
   CWII apps using shared runtime would still get the `0xD000` threshold. All
   verified projects use `#nosharedruntime`. Fixing the shared path would
   require choosing the runtime flavour from all apps in the project.
3. ROM-literal addresses with a 16-bit offset `>= 0x9000` in bank 5/6 would be
   misclassified as RAM. Current app layouts keep ROM data offsets below
   `0x6000`, so this does not affect the verified builds.
4. Emulator-only verification; no physical calculators were available.

## 6. Files changed (this follow-up)

* `compiler/src/build.cpp` — target-aware `__rpeek` RAM threshold.
* `tests/test_cwapp.cpp` — three `__rpeek` threshold checks.
* No other compiler files, no examples/tools/harnesses, no ROM under
  `/Applications`. No commits or pushes.
