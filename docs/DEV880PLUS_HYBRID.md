# fx-880BTG PLUS (FY-523A) — WORKING hybrid ROM: native menu → Hex Editor → native menu

Date: 2026-12-13. Author: subagent (hybrid ownership).
Companion 92B work: `/Volumes/System (USB)/tmp/DEV92B_EXIT_TO_MENU.md`,
`/Volumes/Code/Wiz/examples/dev92b/build_hybrid_92b.sh`.

**Status: SOLVED and live-verified in CasioEmuMsvc.** A pristine FY-523A ROM is
patched with `cwmode --model 880` (using an FY-523A signature adapter) so the
flat `#for 880` hex editor becomes a native menu mode labelled **Hex Editor**
with the approved icon; patching its `__wiz_halt` to `B 0x3D900` makes HOME
resume the real firmware main loop and repaint the native menu — no "Bye".
The stock ROM under `/Applications` was never modified (hash re-verified).

---

## 1. Deliverables and hashes (SHA-256)

```
708e40d7970cfd74743a1eaa5f7f3537143aed83d8693efa4e15db9fc67767d3
    /Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-880BTG PLUS/rom.bin
    stock, 0x80000 bytes, version "FY-523A " at 0x5FFEE — UNCHANGED

1ed90c375760bf3dc13634c459beb63bbc6cc47ebfbbfd74b38e4af826d0271c
    /Volumes/Code/Wiz/examples/dev880plus/hex_editor_880plus.bin
    flat program (13444 bytes); reset vector 00 F0 A8 00 => $$start_up 0xA8

06a620f0a9a60793083873a05aaaa702272bdca48ec5476d4ce4e9730aa68502
    /Volumes/Code/Wiz/examples/dev880plus/mode_icon.png
    approved 64x16 hex-grid icon (copy of .../hexapp/icon.png)

53dfc24b33ad68c785d248c81305ce57b6b474585007f1c998e0e04b75f78e12
    /Volumes/Code/Wiz/examples/dev880plus/mode_label.png
    approved 64x13 CW Text "Hex Editor" label
    (copy of .../hexapp/hex_editor_cwapp.label.png)

d55465cf43c1f15833405f91b2f9c61922ae9f94004d03ed36e5239947c55d79
    .../tmp/dev880plus/hybrid/planted.bin   (temporary canonical-signature ROM)

f36c499dc9951b9b5259d6061d7768bb963856d3f200a03be91310a7f62ba10d
    .../tmp/dev880plus/hybrid/cwmode-pre.bin  (cwmode output, before finalize)

751e9bb002858e53fc0f6d8bbd63531203eead49a5a372e865fcba2c95f946f5
    /Volumes/Code/Wiz/examples/dev880plus/hex_editor_880plus.hybrid.bin
    FINAL hybrid ROM (524288 bytes), deterministically reproduced by the script
```

Full descriptor: `/Volumes/Code/Wiz/examples/dev880plus/hex_editor_880plus.hybrid.json`.
All scratch artifacts: `/Volumes/System (USB)/tmp/dev880plus/hybrid/`.

Owned source files (all NEW, no parent-owned file edited):

| Path | Role |
|---|---|
| `/Volumes/Code/Wiz/examples/dev880plus/build_hybrid_880plus.sh` | reproducible build driver |
| `/Volumes/Code/Wiz/examples/dev880plus/plant_fy523a.py` | FY-523A signature discovery + cwmode-signature planting |
| `/Volumes/Code/Wiz/examples/dev880plus/finalize_hybrid_880plus.py` | restore planted bytes, overlay, halt patch, mode-count restore |
| `/Volumes/Code/Wiz/examples/dev880plus/mode_icon.png`, `mode_label.png` | approved icon/label copies |
| `/Volumes/Code/Wiz/examples/dev880plus/hex_editor_880plus.hybrid.bin/.json` | final ROM + descriptor |
| `/Volumes/System (USB)/tmp/DEV880PLUS_HYBRID.md` | this report (+ copy under `/Volumes/Code/Wiz/docs/`) |

---

## 2. The correct `__wiz_halt` patch target for FY-523A

Derived from the cwmode-generated dispatcher, not copied from the 92B's `0x34AF2`.

`cwmode --model 880` replaces the firmware's main hook at `main_hook = 0x3D8FC`
(`BL 0x4B338; B 0x3D900`) with a dispatcher. Its resume instruction is emitted
at `main_hook + 4`. Live disassembly of the built ROM (from `proof-final.log`):

```
0x5C9F2  F300 D900    B   f_3d900        ; resume firmware main loop
0x5C9F6  F001 00A8    BL  f_a8           ; OUR mode entry (flat $$start_up)
0x5C9FA  CEFB         B   .l_8           ; -> 0x5C9F2
```

Therefore the halt patch target is **`main_hook + 4 == 0x3D900`**, encoded
with cwmode's `B()` helper (`00 F{(addr>>16)&0xF} lo hi`) as **`00 F3 00 D9`**.
This matches the independent cwapp evidence in `DEV880PLUS_CWAPP.md` (resume
path `... → 0x3D900 → 0x3D8A8 → 0x2BFDC`, idle `0x731C`). The 92B equivalent
was `main_hook 0x34AEE → 0x34AF2`; using it here would be wrong.

The flat image's `__wiz_halt` self-branch is at `0x1DC`; the script finds it by
signature (`00 F0` + target == own address) rather than hardcoding it.

---

## 3. Signature-discovered addresses (FY-523A)

`plant_fy523a.py` discovers all of these from the ROM bytes (the `FY-523A `
marker at `0x5FFEE` is only a model gate, never a patch site):

| Item | Address | Notes |
|---|---|---|
| mode-count reference | `0x49D96` | `ce f8 01 f? … fe e1 10 90 …` signature |
| mode count byte | `0x230C` (13 → 14) | overwritten by the flat overlay; restored |
| mode table | `0x655E` | 8-byte records, id at +7 |
| string table | `0x6938` | 4-byte `ptr24,00` records, count+1 then erased |
| menu hook | `0xEBF8` | byte-identical menu signature to 92B |
| mode hook 1 / 2 | `0x49E92` / `0x4A10A` | FY-523A prefixes `00 86` / `fe ff` |
| main entry / main func | `0x7480` → `0x3D800` | |
| main hook / comp func | `0x3D8FC` / `0x4B338` | resume `0x3D900` |
| first free flash | `0x5C812` | dispatcher appended here |

`cwmode --model 880 planted.bin --info` output:

```
model 880 / rom 524288 bytes (window 60000)
mode count 13 at 230C
main entry 0:7480 -> 3D800
main hook 3:D8FC (comp 4B338)
menu hook 0:EBF8
mode hooks 4:9E92, 4:A10A
mode table 655E / string table 6938
code end 5:C812 (14318 bytes free)
```

---

## 4. Why signature planting was necessary

The built `cwmode --model 880` analyzer hardcodes EY-007A (fx-92B) signatures;
on the stock FY-523A ROM it fails with `signature not found: mode count
reference`. The parent-owned `compiler/src/cwmode_880plus.hpp` already solved
this for the cwapp path with a canonical-signature adapter. I did **not** edit
`compiler/**`; instead `plant_fy523a.py` replicates the same idea as a file
transform:

1. Discover FY-523A addresses by structural signatures.
2. Rewrite **only** the bytes the cwmode analyzer inspects into its canonical
   pattern (embedding the discovered addresses) — 59 bytes across 5 spans
   (`0x49D96`, `0xEC86`, `0x3D8F9`, `0x49E80`, `0x4A102`).
3. Run the unmodified stock `cwmode` on that temporary copy.
4. `finalize_hybrid_880plus.py` restores every planted byte cwmode did not
   itself overwrite (diff of planted vs cwmode output), then applies the real
   hybrid changes. No firmware function is fabricated; all real patch bytes
   come from the existing, proven cwmode writer.

---

## 5. Build commands (reproducible)

```sh
/Volumes/Code/Wiz/examples/dev880plus/build_hybrid_880plus.sh
# stock ROM: 708e40d7...fc67767d3 (unchanged)
# discovers FY-523A signatures (resume 0x3D900), plants, runs cwmode, finalizes:
#   halt 0x1DC -> 00 F3 00 D9 (B 0x3D900); mode count 0x230C restored to 14
# final: .../hex_editor_880plus.hybrid.bin
#        751e9bb002858e53fc0f6d8bbd63531203eead49a5a372e865fcba2c95f946f5
```

Inside the script:

```sh
WIZC=/Volumes/Code/Wiz/build/wizc
CWMODE=/Volumes/Code/Wiz/build/cwmode
$WIZC --target 880 -o hex_editor_880plus.bin hex_editor_880plus.cwiz
python3 plant_fy523a.py stock.bin planted.bin plant.json
$CWMODE --model 880 planted.bin cwmode-pre.bin --modes 1 --code E1 \
    --icon mode_icon.png --name mode_label.png --name mode_label.png \
    --entry 0xA8 --json
python3 finalize_hybrid_880plus.py stock.bin planted.bin cwmode-pre.bin \
    hex_editor_880plus.bin plant.json hex_editor_880plus.hybrid.bin \
    hex_editor_880plus.hybrid.json
```

Overlay mechanics (same as the 92B hybrid): `cwmode` runs **before** the
overlay (the flat image's early bytes mimic the main-entry signature), and the
program is copied from file offset `0x6` so the stock 6-byte reset vector is
preserved. The only firmware byte clobbered by this 13 KB overlay that matters
is the mode-count byte at `0x230C`; it is restored to cwmode's value (14).

---

## 6. Live verification (CasioEmuMsvc, CWII / hardware id 5)

Disposable model directory: `/Volumes/System (USB)/tmp/dev880plus/hybrid/model/`
containing only `config.bin`, `config.json`, `interface.png`, `rom.bin` —
**stale `ram.dmp` deleted before every launch** (a stale dump gives a blank
LCD). Nothing under `/Applications` was written.

```sh
APP=/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app
CTL=/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl
open -n -a "$APP" --args "/Volumes/System (USB)/tmp/dev880plus/hybrid/model"
# private session PID 73085; proof script: proof.sh, raw log: proof-final.log
```

### 6.1 Native menu has the labelled app

`final-boot.png` / `final-boot-lcd.png`: stock-looking menu (Calculate /
Statistics / Distribution / Spreadsheet / Table / Equation).
After `PageDown` ×3, `final-menu.png` / `final-menu-lcd.png` show the appended
14th mode with the approved icon (`AD 20 / B9 A7`, inverse cell) and the CW
Text label **Hex Editor**, highlighted.

### 6.2 Launching shows the 4-row editor with an inverse cell

Breakpoint at the mode entry:

```
bp set 0xA8 ; key press Return
  state paused, pc 0xA8, sp 0xF000, lr 0x5C9FA   # dispatcher BL 0xA8, firmware SP
```

`final-hex.png` / `final-hex-lcd.png` show the 4 rows (addresses `0000/0008/
0010/0018`), the hex bytes, `Pos: 0000`, and the inverse-video selected cell.

### 6.3 HOME returns to the native menu — breakpoint/PC trace (no "Bye")

```
bp set 0x1DC ; disasm 0x1DC 1
  0x01DC  F300 D900    B   f_3d900            # patched halt
key press Home
  state paused, pc 0x1DC, sp 0xF000, lr 0x2912
step -> 0x3D900   (firmware main-loop resume)
step -> 0x3D8A8
step -> 0x2BFDC   (firmware menu refresh)
step -> 0x2BFDE
bp clear 0x1DC ; resume
  state running, pc 0x731C, sp 0xECB2, lr 0x72EA   # firmware idle loop
```

`final-exit.png` / `final-exit-lcd.png` show the native menu with **Hex Editor**
still highlighted and no app/"Bye" text. Raw log: `proof-final.log`.
The `lr 0x2912` at the halt confirms `main()` returned through the editor's own
code into the patched `__wiz_halt`.

---

## 7. Honest blockers / limits

1. Emulator-verified only; no physical fx-880BTG PLUS was available.
2. The flat overlay overwrites low firmware ROM from `0x6` to `0x348A`; only the
   mode-count byte (`0x230C`) is restored. This matches the proven 92B hybrid
   approach, but it is a byte-restore hack, not a relocation pass. Tested with
   this 13 KB program only; a larger program could clobber other firmware state.
3. Signature planting relies on FY-523A's byte-identical menu/mode code; the
   second language block of the string table has a 96-byte stride vs cwmode's
   hardcoded 60 — only language 0 (the live menu) was exercised.
4. One added mode (`E1`) was verified; multi-mode/multi-app installs were not.
5. Host `Home` (emulator code `0x17`, ki=7/ko=1) is the reliable exit key. The
   editor's own `isMENU` compares scan code `0x30`; both map to the same physical
   HOME via the keyboard layer (consistent with the 92B findings).
6. Another concurrent emulator session (PID 69434, cwapp work) was running; my
   proof used a separate private instance/socket (PID 73085) and did not touch it.
7. `casioctl shutdown` exits the whole app; `hw reload-rom` does not reset the
   CPU — the proof script calls `reset`/`resume` deliberately.

---

## 8. Screenshots (exact paths)

All under `/Volumes/System (USB)/tmp/dev880plus/hybrid/` (4× nearest-neighbour
LCD crops of region `(30,95,245,170)` from the 284×562 screenshots):

| File | Proves |
|---|---|
| `boot.png`, `boot-lcd.png` | native menu boots from the hybrid ROM |
| `pd2-lcd.png`, `pd3-lcd.png` | added mode visible / selectable |
| `hex-running-lcd.png` | app splash "Hex Editor 880+ / CWII 4-row hex" |
| `hex-editor-lcd.png` | 4 rows + inverse cell (initial exploration) |
| `exit-to-menu-lcd.png` | HOME returns to native menu (initial exploration) |
| `final-boot.png`, `final-boot-lcd.png` | FINAL ROM boots to native menu |
| `final-menu.png`, `final-menu-lcd.png` | FINAL: labelled "Hex Editor" mode |
| `final-hex.png`, `final-hex-lcd.png` | FINAL: 4-row editor + inverse cell |
| `final-exit.png`, `final-exit-lcd.png` | FINAL: HOME → native menu, no "Bye" |
| `proof-final.log` | full breakpoint/PC trace + hashes |
