# fx-92B Secondaire — remove the startup erase of 0xB1E0..0xB551

Status: **DONE — evidence-backed patch produced and verified**.
Date: 2026-12-12. Constraint honoured: **no ROM under `/Applications` was modified**; all work is on copies under `/Volumes/System (USB)/tmp/dev92b/`.

---

## 1. ROM identity

| Role | Path | Size | SHA-256 |
|---|---|---|---|
| Authority (read-only) | `/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/rom.bin` | 0x100000 (1,048,576) | `3c5b26a5518326db72882d2f7cb9c394f33b3ee5b9a23b9aff71a33112b20e06` |
| Working copy (stock) | `/Volumes/System (USB)/tmp/dev92b/92b-original.bin` | 0x100000 | same SHA as above |
| Reference (not patched) | `/Volumes/Code/PicoEASE-build/FX92B.BIN` | 0x60000 (393,216) | `6808e77a4bd75636696ac0b18093ab2af9a74417ac8e32bc003ab4fb36e43574` — byte-identical to first 0x60000 of stock ROM |
| **Patched output** | `/Volumes/System (USB)/tmp/dev92b/rom_no_b1e0_erase.bin` | 0x100000 | `247881d4237f42a20d13758621e1d5fde50296362d2c1042fdb686a53154317d` |
| Patch descriptor | `/Volumes/System (USB)/tmp/dev92b/rom_no_b1e0_erase.patch.json` | — | original/new bytes + disassembly |

The model dir was discovered at the path given by the caller. It contains `config.bin`, `config.json` (`"model_name": "fx-92B Secondaire"`, `format: CasioEmuMsvc.ModelInfo`), `interface.png` (284×575). `config.json` identifies hardware as CWII (nX-U16, `hardware_id = 5`, `EY-007A`). The ROM is **not** in `/Volumes/Code/CasioEmuMsvc-Mod/models`; the empty `fx-92B Secondaire` dirs under prior Emu580.app bundles are decoys.

---

## 2. How the erase was found (evidence)

### 2.1 Static byte scan
A raw little-endian word scan over the whole ROM found **zero** occurrences of `0xB1E0`/`0xB1CE` and no `L`/`ST` operand of the form `, B1xx` or `, B5xx`. So the range is **not** addressed by a literal; the start address is computed (base `0x9932` + displacement `0x249C`), which is why the usual literal scan missed it.

### 2.2 Dynamic memory breakpoint (decisive)
Using the CtlServer-enabled emulator and `casioctl`:

```
casioctl -s <stock 92B session> bp mem 0xB1E0 0x100 write --record
casioctl -s <session> bp mem 0xB2E0 0x100 write --record
casioctl -s <session> bp mem 0xB3E0 0x100 write --record
casioctl -s <session> bp mem 0xB4E0 0x72  write --record
casioctl -s <session> reset
casioctl -s <session> --json bp hits 0xB1E0 write
```

Result (stock ROM): every address in `0xB1E0..0xB551` is written with value `0x00`; no hit at `0xB552`. Recorded hit:

```
PC 0x25878  LR 0x4207C  VALUE 0x00
stack:
  function 00CF46 returns to 034A6A - lr pushed at EFFC
  function 041FE0 returns to 00D042 - lr pushed at EFF8
  function 025860 returns to 04207C
registers at hit: er0=0x0000 er4=0xB1E0 er8=0xB1CE er12=0xB1E0 sp=0xEFE8
```

`PC 0x25878` is the post-store PC; the actual write instruction is at `0x25876`.

### 2.3 Disassembly of the erase loop — generic fill routine `0x25860`

```
25860: 5E FE   PUSH    ER14
25862: 1A AE   MOV     ER14, SP
25864: 6E F8   PUSH    XR8
25866: 6E F4   PUSH    XR4
25868: 5E FC   PUSH    ER12
2586A: 25 FA   MOV     ER10, ER2        ; fill byte (low byte of arg ER2)
2586C: 05 F8   MOV     ER8, ER0         ; save original dest pointer
2586E: A0 86   MOV     R6, R10          ; byte to store (0x00 here)
25870: 05 F4   MOV     ER4, ER0         ; dest pointer
25872: 07 CE   B       $25882
25874: 45 FC   MOV     ER12, ER4
25876: 41 96   ST      R6, [ER4]        ; <-- the write caught by the BP
25878: 81 EC   ADD     ER12, 1
2587A: C5 F4   MOV     ER4, ER12
2587C: 42 BC   L       ER12, ER14[02]   ; remaining count on stack
2587E: FF EC   ADD     ER12, -1
25880: C2 BC   ST      ER12, ER14[02]
25882: 00 E0   MOV     ER0, 00
25884: 42 BC   L       ER12, ER14[02]
25886: C7 F0   CMP     ER0, ER12
25888: F5 C1   BLT     $25874           ; loop back-edge
2588A: 85 F0   MOV     ER0, ER8         ; return original dest
...
25896: 1F FE   RT
```

### 2.4 Caller — startup routine `0x41FE0`, Algorithm-mode branch

`0x41FE0` loads `ER4 = 0x9932` (`MOV R4,32; MOV R5,99`) and dispatches on `R0`:

```
41FE8: 03 70   CMP     R0, 03   -> clear spreadsheet-ish ranges
41FEC: 0D 70   CMP     R0, 0D   -> clear other ranges
41FF0: 0E 70   CMP     R0, 0E   ; Algorithm mode
41FF2: 3B C9   BEQ     $4206A
...
4206A: 84 00   MOV     R0, 84          ; count low
4206C: 03 01   MOV     R1, 03          ; count high -> 0x0384 = 900 bytes
4206E: 5E F0   PUSH    ER0              ; push count
42070: 00 E2   MOV     ER2, 00          ; fill value = 0
42072: 45 F0   MOV     ER0, ER4         ; 0x9932
42074: 9C 10   ADD     R0, 9C
42076: 18 61   ADDC    R1, 24           ; 0x9932 + 0x249C = 0xB1CE
42078: 01 F2 60 58   BL    $25860       ; <-- CLEARS 0xB1CE..0xB552 WITH 0
4207C: 02 E1   ADD     SP, 2            ; pop count
4207E: 01 F0 A2 7E   BL    $07EA2       ; seeds 6 initial program bytes at 0xB1CE
42082: 00 F4 F4 1F   B     $41FF4
```

`0x07EA2` copies 6 bytes from ROM `0x33DA` into `0xB1CE` via `BL 0x300DE` — this is why a stock RAM dump has `F9 03 F9 01 F9 02` at `0xB1CE..0xB1D3`. It is **not** part of the erase and is preserved by the patch.

Startup call site (also confirmed by the BP stack trace "returns to `034A6A`"):

```
34A66: 01 F0 46 CF   BL    $0CF46
...
0D036: 0D 00         MOV   R0, 0D
0D038: 01 F4 E0 1F   BL    $41FE0
0D03C: 0E 00         MOV   R0, 0E
0D03E: 01 F4 E0 1F   BL    $41FE0       ; <-- triggers the 0x0E clear at startup
0D042: 01 F1 DE 7F   BL    $17FDE
```

Reset vector: `0x0002: 5A 63  start $635A` → init-table copy → `B 0x34A32`.

---

## 3. The patch

Minimal instruction substitution at **ROM file offset 0x42078**:

| Address | Original bytes | Original disassembly | New bytes | New disassembly |
|---|---|---|---|---|
| 0x42078 | `01 F2 60 58` | `BL $25860` | `8F FE 8F FE` | `NOP` / `NOP` |
| 0x5FFF6 | `30 69` | stored CWII SUM `0x6930` | `73 B6` | stored SUM `0xB673` (recomputed) |

`8F FE` is a verified 2-byte NOP in this CPU (e.g. stock `0x0611A`). Replacing the 4-byte `BL` with two NOPs:
- removes **only** the 900-byte fill (`0xB1CE..0xB552`, including the requested `0xB1E0..0xB551`);
- keeps `PUSH ER0` / `ADD SP,2` stack balance (the pushed count is still popped at `0x4207C`);
- keeps `BL 0x07EA2` (initial 6-byte program seed), `BL 0x41FE0` for mode `0x0D`, and every other startup action;
- does not touch the shared fill routine itself, so other callers of `0x25860` are unaffected.

Only 6 bytes differ from stock (4 code + 2 checksum). Patched SHA-256: `247881d4237f42a20d13758621e1d5fde50296362d2c1042fdb686a53154317d`.

Descriptor: `/Volumes/System (USB)/tmp/dev92b/rom_no_b1e0_erase.patch.json`.

---

## 4. Verification

1. **Disassembly (`disdrv`, patched ROM)** — `0x42078: 8F FE NOP`, `0x4207A: 8F FE NOP`, `0x4207C: ADD SP,2`, `0x4207E: BL $07EA2` unchanged.
2. **Boot** — headless model `/Volumes/System (USB)/tmp/dev92b/patched-model` (temporary session PID 37958) booted successfully (`state running`, `pc 0x611A`) during the checks. Checksum updated so SUM stays consistent. The temporary emulator process has since exited; the model dir remains under `/Volumes/System (USB)/tmp/dev92b/patched-model/` for relaunch with:
   `SDL_RENDER_DRIVER=software SDL_VIDEODRIVER=dummy <CasioEmuMsvc binary> /Volumes/System (USB)/tmp/dev92b/patched-model`
3. **Memory breakpoint after reset (patched)** — no recorded writes at `0xB1E0`, `0xB200`, `0xB300`, `0xB400`, `0xB551`. Control breakpoint at `0xB1CE` **does** hit (`PC 0x300F6`, `LR 0x7EBC`, from `BL 0x07EA2`), proving the reset executed startup and the watches were armed.
4. **Persistence differential** — `casioctl write 0xB200 deadbeef` then `reset`:

   | ROM | before reset | after reset |
   |---|---|---|
   | stock | `de ad be ef` | `00 00 00 00` (erased) |
   | patched | `de ad be ef` | `de ad be ef` (survives) |

   This is the functional goal: contents of `0xB1E0..0xB551` are no longer destroyed at startup, so a "Delete All" action can be meaningfully exercised.

Tooling used: `disdrv` (`/Volumes/System (USB)/tmp/cwmac/disdrv`, nX-U16), full dev disassembly `/Volumes/System (USB)/tmp/dev92b/rom_full_disas.txt`, `casioctl` (`/Volumes/Code/CasioEmuMsvc-Mod/build/tools/casioctl/casioctl`) against CtlServer sessions.

---

## 5. Honest blockers / limitations

- The full **"Delete All" UI flow was not driven to screenshots**. Verification is at the ROM/execution level (breakpoint absence + persistence test), which directly demonstrates the requested behaviour change; a UI-level menu test would require mapping the 92B key matrix and navigating the French menu, which was out of scope for this patch task.
- The patch's effect is not limited to the literal sub-range `0xB1E0..0xB551`: the erase call actually covers `0xB1CE..0xB552` (900 bytes). Disabling the call necessarily preserves the whole 900-byte window. The subsequent 6-byte seed at `0xB1CE..0xB1D3` still runs, so `0xB1CE..0xB1DF` is not simply left random.
- Because the fill call is inside `0x41FE0`, the same erase is also skipped when Algorithm mode is entered later via `0x4076A` (mode-change path with flag `0x9211`). This is consistent with "remove the erase", but is a side effect beyond startup strictly speaking.
- No hardware (real calculator) test was performed.
- The stock ROM under `/Applications` remains untouched; all patches live under `/Volumes/System (USB)/tmp/dev92b/`.
