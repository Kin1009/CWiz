# DEV92B port report — CY-23D Hex Editor + KeyTest → fx-92B Secondaire (CWII)

Date: 2026-12-12. Status: **both DEV forks compile; both verified live under CasioEmuMsvc as CWII hardware id 5**. No ROM under `/Applications` was modified. The canonical CY-23D sources under `/Volumes/Code/Wiz/examples/cwapplink/` were left untouched.

## 1. Files and status

| Item | Path | State |
|---|---|---|
| Canonical source (read-only) | `/Volumes/Code/Wiz/examples/cwapplink/hex_editor_580_patch.cwiz` | unchanged, SHA-256 `29d2d0aa…de779d` |
| Canonical source (read-only) | `/Volumes/Code/Wiz/examples/cwapplink/keytest_exitfix.cwiz` | unchanged, SHA-256 `007d5274…277bea` |
| DEV fork | `/Volumes/Code/Wiz/examples/dev92b/hex_editor_92b_dev.cwiz` | new, SHA-256 `9b69ce21…f8925839cc` |
| DEV fork | `/Volumes/Code/Wiz/examples/dev92b/keytest_92b_dev.cwiz` | new, SHA-256 `39486360…db38627` |
| Built image | `/Volumes/Code/Wiz/examples/dev92b/hex_editor_92b_dev.bin` | 12,402 B, SHA-256 `53c7bbe6…7fa239a36a8f124c6427` |
| Built image | `/Volumes/Code/Wiz/examples/dev92b/keytest_92b_dev.bin` | 3,558 B, SHA-256 `6d82991e…ab56802` |
| Listings | `…/dev92b/hex_editor_92b_dev.asm`, `…/dev92b/keytest_92b_dev.asm` | generated |
| DEV model dirs | `/Volumes/System (USB)/tmp/dev92b/hexeditor-model/`, `…/keytest-model/` | copies of the 92B model with `rom.bin` replaced by the DEV images; `ram.dmp` deliberately **not** copied |

The 92B model was discovered at `/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/` (`config.bin`, `config.json`, `interface.png`, `rom.bin` 1,048,576 B, SHA-256 `3c5b26a5…3b3ee5b9a23b9aff71a33112b20e06`). It was **not** under `/Volumes/Code/CasioEmuMsvc-Mod/models/`. The secondary reference `/Volumes/Code/PicoEASE-build/FX92B.BIN` is only 393,216 B with a different SHA-256 (`6808e77a…e43574`) and was not relied on.

## 2. Build commands

```sh
mkdir -p /Volumes/Code/Wiz/examples/dev92b
cp /Volumes/Code/Wiz/examples/cwapplink/hex_editor_580_patch.cwiz \
   /Volumes/Code/Wiz/examples/dev92b/hex_editor_92b_dev.cwiz
cp /Volumes/Code/Wiz/examples/cwapplink/keytest_exitfix.cwiz \
   /Volumes/Code/Wiz/examples/dev92b/keytest_92b_dev.cwiz

cd /Volumes/Code/Wiz/examples/dev92b
wizc --target 880 -o hex_editor_92b_dev.bin hex_editor_92b_dev.cwiz
# CC hex_editor_92b_dev.cwiz -> hex_editor_92b_dev.bin
#     [880 ML620909 nX-U8/100] 37 variables, 12402 bytes ROM
wizc --target 880 -o keytest_92b_dev.bin keytest_92b_dev.cwiz
# CC keytest_92b_dev.cwiz -> keytest_92b_dev.bin
#     [880 ML620909 nX-U8/100] 5 variables, 3558 bytes ROM
```

Both sources carry `#for 880` (canonical alias for CWII / internal target `cwii`). The CY-23D `#patch cwreloc1`, `#slot 2`, `#cwapp`, `#avoidmem`, ROP pivot and firmware-menu pokes were removed; these are U16/`cwapp` firmware-patch constructs.

## 3. Verified key-code mapping (A–F and navigation)

Compiler evidence:

* `/Volumes/Code/Wiz/compiler/src/wiz.cpp` lines 23–43 define `KEY_CONSTS` (the non-CW table); lines 45–62 define `CW_KEY_CONSTS`. `key_consts()` (lines 66–70) returns `KEY_CONSTS` unless target is `cw`/`cwapp`/`cwreloc`. With `--target 880` (`cwii`) the compiler therefore uses **`KEY_CONSTS`**.
* `/Volumes/Code/Wiz/docs/API.md` lines 338–344 transcribe the same 880/CWII scan codes (`K_X=59`, `K_FRAC=51`, `K_SQRT=43`, `K_POWER=35`, `K_SQUARED=27`, `K_LOGAB=19`, `K_UP=32`, `K_DOWN=34`, `K_LEFT=41`, `K_RIGHT=25`, `K_AC=29`, `K_DEL=37`, `K_HOME=48`, `K_SETTINGS=57`, `K_EXE=15`).
* Physical evidence: `/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/interface.png` shows the A–F row labelled `x`, `frac`, `√`, `x^□`, `x²`, `;`. The fx-880BTG `interface.png` shows `logₐ□` in the sixth position, matching the compiler's `K_LOGAB=19` name for that physical key; the fx-92B relabels that same scan position `;`.

Empirical evidence: KeyTest displays raw `key()` values; with the DEV image loaded, each calculator key was held via `casioctl key hold` and the program's `k` global was read live from RAM at `0x9000` (`casioctl -s <pid> read 0x9000 2`). The key held was identified from the highlighted physical key in screenshots. Results:

| fx-92B key label | Host key used by ctl | Raw `key()` code | Compiler constant | Hex digit |
|---|---|---|---|---|
| A = `x` | `A` | `0x3B` (59) | `K_X` | A (10) |
| B = `frac` | `S` | `0x33` (51) | `K_FRAC` | B (11) |
| C = `√` | `D` | `0x2B` (43) | `K_SQRT` | C (12) |
| D = `x^t` | `J` | `0x23` (35) | `K_POWER` | D (13) |
| E = `x²` | `K` | `0x1B` (27) | `K_SQUARED` | E (14) |
| F = `;` | `L` | `0x13` (19) | `K_LOGAB` position | F (15) |

Navigation codes also confirmed live: Up `0x20`, Down `0x22`, Left `0x29`, Right `0x19`, AC `0x1D` (host `Space`), DEL `0x25` (host `Backspace`), EXE `0x0F` (`Return`), SETTINGS/OPTN `0x39` (host `Left Shift`), HOME `0x30` (host `Home`), OK `0x21`, PGUP `0x10`, PGDOWN `0x11`. Numerics `0..9` = `0x0B,0x3F,0x37,0x2F,0x3E,0x36,0x2E,0x3D,0x35,0x2D` (shared with the CW map).

Note: the CY-23D fork's old map (`A=59` via `K_NEG`, `D=35` via `K_SIN`, etc.) happens to reuse the same numeric scan codes, but the *labels and compiler constants* are different on CWII. The DEV fork now names the CWII constants explicitly.

## 4. Live verification (CasioEmuMsvc, CWII id 5)

Model preparation (original ROM copied read-only; compiled flat image installed as the model ROM):

```sh
BASE="/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire"
mkdir -p "/Volumes/System (USB)/tmp/dev92b/hexeditor-model"
cp "$BASE/config.bin" "$BASE/config.json" "$BASE/interface.png" \
   "/Volumes/System (USB)/tmp/dev92b/hexeditor-model/"
cp /Volumes/Code/Wiz/examples/dev92b/hex_editor_92b_dev.bin \
   "/Volumes/System (USB)/tmp/dev92b/hexeditor-model/rom.bin"
open -n /Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app \
     --args "/Volumes/System (USB)/tmp/dev92b/hexeditor-model"
# casioctl sessions reported: hardware CWII (id 5), model "fx-92B Secondaire"
```

`casioctl` used: `/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl` (protocol 1).

Observed:

* Hex Editor boots with `Hex Editor 92B DEV / CWII U8 4-row/hex / press any key` — `…/dev92b/hex-boot-lcd.png`.
* 4 data rows plus `pos:` status render correctly — `…/dev92b/hex2-main-lcd.png`.
* Right moves the inverse-video cell and status to `0001` — `…/dev92b/hex-final-right-lcd.png`.
* OPTN (SETTINGS) menu shows `1. Jump to ...`, `2. Exit`, `3. ROP: n/a CWII`, `4. Injection mode`, `AC: back` — `…/dev92b/hex-optn-final-lcd.png`.
* Jump to `9000` works (`pos: 9000`) — `…/dev92b/hex-jump9000-final-lcd.png`.
* Typing `A` then `S` at `0x9000` performs a real byte write: `casioctl read 0x9000 2` → `ab 10` — `…/dev92b/hex-write-final-lcd.png`, `…/dev92b/hex-inject-final-lcd.png` (injection UI).
* Pressing option `3` leaves the menu unchanged (ROP disabled) — `…/dev92b/hex-rop3-final-lcd.png`.
* HOME exits cleanly: LCD shows `Bye`, PC settles at the boot halt `0x1DC` — `…/dev92b/hex-home-final-lcd.png`.
* KeyTest shows raw hex key codes (`KEY: 003B` for `x`, etc.) and exits on HOME with `Bye` — `…/dev92b/keytest-boot-lcd.png`, `…/dev92b/keytest-Home-text.png`, plus the earlier per-key screenshots `…/dev92b/keytest-{A,S,D,J,K,L}-text.png` and the RAM read log above.

A correctness fix was needed during verification: `exitFlag` was declared without an initializer, and on this embedded target globals are not automatically zeroed (the copied `ram.dmp` left it at 1, causing an immediate exit). It is now `int exitFlag = 0;`. The rebuilt image is the one verified above.

## 5. Execute ROP decision

**Disabled.** The CY-23D launcher uses `ropPivot()`: an nX-U16/100 (ML620906) firmware-patch gadget at a verified ROM address (`MOV R14,#D4; MOV R15,#E9; MOV SP,ER14; POP PC`, PC `0x1375C`, with 4-byte ROP words and U16 gadget addresses from `CY23D_RAM_CHAIN.md`). The fx-92B is CWII / nX-U8/100 with a different core, RAM map (`0x9000..0xF000`), shadow buffer (`0xCA54..0xE253`) and no verified U8 pivot or gadget chain. No CWII equivalent was verified, so option 3 is inert (labelled `ROP: n/a CWII`) instead of shipping an untested stack pivot. Injection mode still performs real `peek()`/`poke()` byte writes, which is the usable primitive on this target.

## 6. Honest blockers / caveats

* Verification is emulator-only; no physical fx-92B was available.
* The built `.bin` files are flat CWII program images (12 KB / 3.5 KB), not patched copies of the 1 MB stock 92B ROM. This is the `customromrun`-style workflow for CWII plain programs. The 1 MB stock ROM remains untouched.
* Key code `0x13` is named `K_LOGAB` in the compiler table because that is the fx-880BTG label; on the fx-92B the same scan position is the `;` key. This is documented, not hidden.
* KeyTest's clean exit is HOME (`0x30`) with a `Bye` frame and a return from `main()`. There is no `exit()` / `MENU` firmware return on a plain CWII program, unlike the CY-23D `cwapp`.
* `casioctl reset` does not clear RAM; for clean runs the model folder must omit `ram.dmp` (as the DEV model folders do). This was an emulator-workflow gotcha, not a source defect.
* The copied DEV model folders under `/Volumes/System (USB)/tmp/dev92b/` are scratch artifacts; delete them freely. The deliverable sources and binaries are in `/Volumes/Code/Wiz/examples/dev92b/`.
