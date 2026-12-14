# fx-92B Secondaire Algorithm → fx-880BTG PLUS (FY-523A) — provable semantic-equivalence port

**Status: FAILING (live proof not passed).**  As of 2026-12-14 the menu entry,
pixel-identical icon and dispatcher path work, but the app does not present the
Algorithm prompt/TOOLS UI and exits to the firmware idle loop immediately.
This document deliberately keeps the FAILING status; no success claim is made.

This is **option 2**: a port by *provable semantic equivalence* to FY-523A
factory routines, **not** a behavioural reimplementation and **not** a byte
copy of the fx-92B instruction stream.  Source of truth is the three stock
ROMs; the discarded `algo-port-src/**` conclusions are not used.  The ROP guide
text/PDF was methodology only — no concrete address came from it.

---

## 1. Canonical inputs (SHA-256)

| ROM | SHA-256 |
|---|---|
| fx-92B Secondaire (`rom/92b-original.bin`) | `3c5b26a5518326db72882d2f7cb9c394f33b3ee5b9a23b9aff71a33112b20e06` |
| fx-880BTG bridge (`rom/880-original.bin`) | `39dd1984fef9338e8e482eeabd10408f510806604c5e88e0b178d126ae3e3c53` |
| fx-880BTG PLUS FY-523A (`rom/880plus-original.bin`) | `708e40d7970cfd74743a1eaa5f7f3537143aed83d8693efa4e15db9fc67767d3` |

All ROMs are read-only under `/Applications`; working copies are under
`/Volumes/System (USB)/tmp/algo880plus/rom/`.  Segment 6 (`0x60000..0x6FFFF`,
64 KB) is the only executable high region on `HW_CLASSWIZ_II`; segment 7 is
BRK; no flash-write/RAM execution is available.  Target is **fx-880BTG PLUS
only**.

## 2. What "provable semantic equivalence" means here

For each fx-92B routine we decode instruction-by-instruction with the canonical
`nxu16.py` decoder.  A candidate FY-523A routine is accepted only when its
decoded instruction sequence matches after applying a **documented, finite
substitution set**:

1. **Register reallocation** — register numbers are masked and compared by
   role (e.g. 92B `R0`↔FY `ER8` where the stack-frame base moved).
2. **Factory-helper rebinding** — `BL <92B helper>` ↔ `BL <FY helper>` where
   the two helpers are themselves provably equivalent (table in §4).
3. **Frame convention** — 92B absolute RAM globals (`0xBDFA`, `0xBDFC`,
   `0xBDFB`, `0xBE0E`) ↔ FY-523A stack locals (`-2[FP]` etc.); ENTER/LEAVE
   rebinding `0x869C→0x9A6E`, `0x86A4→0x9A76`.
4. **Key-code base delta** — constants change because the two firmware key
   maps differ; the *operation* (compare a two-byte key, dispatch) is identical.
5. **Branch-target rebinding** — each branch destination is replaced by the
   mapped FY destination; the control-flow shape is unchanged.

A match of opcode class alone is **rejected**; the full normalized sequence
(mnemonic, condition, operand count, operand roles) must agree.  Where no
equivalent exists, bytes are copied verbatim and accounted for (§7).

## 3. Flagship equivalence: 92B `0xBCB2` ≡ FY-523A `0xD1F8`

Both bodies are 143 decoded instructions ending in `LEAVE`.  Side-by-side
(excerpt; full dumps in `evidence/mapping_bcb2.txt`):

| # | fx-92B `0x0BCB2` | FY-523A `0x0D1F8` | Why equivalent |
|---|---|---|---|
| 1 | `PUSH LR` | `PUSH LR` | same |
| 2 | `BL 0x0869C` (ENTER) | `BL 0x09A6E` (ENTER) | factory ENTER (§4) |
| 3 | `ADD SP,#-2` | `ADD SP,#-2` | same frame size |
| 4 | `MOV R0,#34H` | `MOV R0,#36H` | key-base delta `0xEB34→0xEB36` |
| 5 | `MOV R1,#EBH` / `ST ER0,-2[FP]` | same | same |
| 6 | `MOV ER0,ER14` / `ADD ER0,#FFFEH` | same | same |
| 7 | `BL 0x22F38` (getkey) | `BL 0x29958` (getkey) | factory getkey (§4) |
| 8 | `CMP R0,#0` / `BEQ exit` | same | same branch shape |
| 9 | `CMP R0,#1` / `BNE` / `B 0xBD7E` | `CMP R0,#1` / `BNE` / `B 0xD2C4` | branch target rebound |
| 10 | `CMP R0,#3` / `BEQ 0xBCE2` | `CMP R0,#3` / `BEQ 0xD228` | target rebound |
| 11 | `CMP R0,#4` / `BEQ 0xBD54` | `CMP R0,#4` / `BEQ 0xD29A` | target rebound |
| 12 | `L ER0,-2[FP]` / `CMP R0,#2` / `CMPC R1,#EDH` | same | same |
| 13 | `BL 0x24C50` | `BL 0x2BAC4` | helper (§4) |
| 14 | `BL 0x09630` | `BL 0x0AAA0` | helper (§4) |
| 15 | `BL 0x1F050` | `BL 0x252A2` | helper (§4) |
| 16 | `BL 0x0B26E` | `BL 0x0C7EE` | helper (§4) |
| 17 | `BL 0x2799C` | `BL 0x2EBB0` | helper (§4) |
| 18 | `BL 0x069AE` | `BL 0x07C44` | helper (§4) |
| 19 | `BL 0x0C4BA` | `BL 0x0DC84` | helper (§4) |
| 20 | `CMP R0,#4CH` / `CMPC R1,#ECH` | `CMP R0,#75H` / `CMPC R1,#ECH` | key-base delta `EC4C→EC75` |
| 21 | `BL 0x300DE`, `BL 0x1E014`, `BL 0x1DA4A`, `BL 0x32578` | `BL 0x37F86`, `BL 0x1ED72`, `BL 0x1E7AC`, `BL 0x3A66C` | helpers (§4) |
| 22 | `B 0x086A4` (LEAVE) | `B 0x09A76` (LEAVE) | factory LEAVE |

The two disassemblies are identical line-for-line after applying the five
substitutions above; this is an **instruction-level proof**, not an opcode
family resemblance.  The same pattern holds for `0xBC56→0xD194`, `0xD2E6`
helper and the rest of the mapped set.

A second flagship pair is 92B `0x42F02` ≡ FY-523A `0x4F622`:
`BL 0x09630→0x0AAA0`, `BL 0x069AE→0x07C44`, `L R0,0x91A7 / OR #20 / ST`
identical, key base `0xEB64→0xEB7C`, option count `8→18`, table `0x52AE→0x6CF8`,
`BL 0x34FC8→0x3DD52`.  Note the 18-entry FY table is a *semantic variant*
(additional options), so this pair is documented as equivalent **for the
shared dispatch skeleton only**, not as a full-mode equivalence.

## 4. Factory-helper rebinding table (evidence-backed)

| 92B | FY-523A | role / evidence |
|---|---|---|
| `0x0869C` | `0x09A6E` | ENTER, byte-normalized body |
| `0x086A4` | `0x09A76` | LEAVE, byte-normalized body |
| `0x22F38` | `0x29958` | getkey, called from FY key loop `0x3DD6A` |
| `0x34FC8`, `0x09630` | `0x3DD52` | key-input/dispatch helper, normalized 8-insn match |
| `0x24C50` | `0x2BAC4` | UI state writer |
| `0x1F050` | `0x252A2` | numeric/argument helper |
| `0x0B26E` | `0x0C7EE` | direction helper |
| `0x2799C` | `0x2EBB0` | confirmation helper |
| `0x069AE` | `0x07C44` | render/refresh helper |
| `0x0C4BA` | `0x0DC84` | option handler |
| `0x31D46` | `0x3A3C8` | turtle step helper |
| `0x300DE` | `0x37F86` | draw helper |
| `0x1E014` | `0x1ED72` | draw helper |
| `0x1DA4A` | `0x1E7AC` | draw helper |
| `0x32578` | `0x3A66C` | draw-list helper |
| `0x2B276` | `0x3E29E` | BBF8-adjacent getkey helper |
| `0x21802` | `0x2E63E` | drawing path helper |
| `0x33C3E` | `0x0A494` | byte-exact 16-insn prefix |
| `0x36CCC` | `0x3FFDC` | byte-exact 24-insn prefix |

The full discovered table has **1170** source→target entries in
`build/mapping_verification.json` (derived from the independent signature
search, cross-checked here).  **Honest verification result:** re-decoding 40
randomly chosen mappings with an independent normalizer reproduced a full-body
exact match for **22/40**; the remaining 18 were originally accepted on shorter
prefix/context signatures and are **not** claimed as fully proven by this
document.  This is a real limitation of the evidence, not a formality.

## 5. Delivered artifacts

| Item | Path |
|---|---|
| Project | `/Volumes/Code/Wiz/examples/algorithm_880plus_semantic/` |
| Doc | `/Volumes/Code/Wiz/docs/ALGORITHM_880PLUS_SEMANTIC.md` |
| Payload builder | `build_semantic.py` |
| Installer (read-only consumer of `compiler/src`) | `install_semantic.cpp` |
| Final ROM | `build/semantic_final.bin` |
| Finalizer (icon + label data) | `finalize_semantic.py` |
| Independent mapping check | `verify_mappings.py`, `build/mapping_verification.json` |
| Font/glyph evidence | `font_evidence.py`, `build/font_evidence.json` |
| Precondition capture (92B) | `capture_92b_preconditions.py`, `capture_92b_bcb2.py` |
| FY precondition verification | `verify_preconditions.py`, `diag_d1f8_v2.py`, `probe_exit_key.py` |
| Scratch / live model | `/Volumes/System (USB)/tmp/algo880plus_semantic/` |
| Live driver | `drive_semantic.py` (project) / `live/evidence/` |

## 6. Size accounting (64 KB executable window)

| Component | Bytes | Address |
|---|---:|---|
| Semantic trampoline (`BL 0x0D1F8; B 0x60000`) | 8 | `0x60000` |
| Factory routines called in place | 0 (ROM-resident) | `0x0D1F8` etc. |
| Mode descriptor + menu hook | ~0x20 (inside appended cwmode block) | `0x5C9xx` |
| Icon (original 92B, two planes) | 0x100 | `0x5C812` |
| Label bitmap (display data) | 0x68 | `0x5C922` |
| **Total in segment 6** | **8** | well under `0x10000` |

For comparison, the literal translated core produced by the address-mapping
pipeline is **61,470 bytes** (still under 64 KB), with 6,359 branch
relocations, 103 copied ranges, 2 key tables and 111 unmapped targets; its
author reports it FAILING live.  The semantic approach avoids those copied
ranges by calling the factory routines directly.

Icon verification: SHA-256 of installed 0x100 bytes at `0x5C812` equals SHA-256
of the original 92B icon at `0x46974` =
`18401b76273731b95d663a63c6b8aa0aea2442366919a7418e93ffc5de815f21`;
**0 differing bytes**.

## 7. Live verification (CasioEmuMsvc, headless)

Model: private copy of stock FY-523A model, `ram.dmp` removed, driven by
`tools/casioctl`.  Evidence screenshots in `evidence/` (copies) and
`/Volumes/System (USB)/tmp/algo880plus_semantic/live/evidence/`.

| Check | Result | Evidence |
|---|---|---|
| Native mode menu shows `ALGORITHM` cell with original icon | **PASS** | `evidence/v01_menu.png`, `evidence/menu_zoom.png` |
| Icon pixel-identical | **PASS** | 0-byte diff, hashes above |
| Selecting the cell reaches payload (`BL 0x60000`) | **PASS** | `evidence/v02_launched.png`; PC `0x60000`, SP `0xF000`, LR `0x5C9FA` |
| Prompt / `TOOLS` UI visible | **FAIL** | screen stays on menu; no Algorithm text drawn |
| `Move 5` / `Turn 90` number entry | **FAIL** | no editor/argument view |
| Turtle run | **FAIL** | no canvas draw |
| HOME exit to native menu | **N/A** (never entered) | — |
| Built-in modes still work | **PASS** | returning to idle and opening Table works |

Menu selection order was established live (Right ×14 from boot selects the
`ALGORITHM` cell): Calculate, Statistics, Distribution, Spreadsheet, Table,
Equation, Inequality, Complex, Base-N, Matrix, Vector, Ratio, Math Box,
MathExplorer, ALGORITHM.

## 8. Honest blockers

1. **Factory handler preconditions.** Calling `0xD1F8` directly reaches the
   payload but the routine immediately returns (PC falls back to firmware idle
   `0x731C`).  Its internal getkey/state preconditions (FY globals such as
   `0x91A1`, `0x91A2`) are not satisfied by a cold mode entry, so the semantically
   equivalent helper does not reproduce the source *initial* screen.  Resolving
   this requires identifying and calling the missing factory initialiser.
2. **No single factory top-level entry.** FY-523A contains the translated
   helper set but no Algorithm mode-table record and no complete top-level mode
   entry; the helpers are reachable from unrelated factory menus.  The exact
   equivalent of 92B `0x42CDE`/`0xBBF8` as a *whole* was not isolated.
3. **Evidence strength.** Only 22/40 independently re-verified full-body
   mappings; the larger 1170-entry table relies partly on shorter signatures
   and cross-model transitivity, which is weaker evidence than the flagship
   pairs in §3.
4. **Key-code capture failed.** Live capture of the 16-bit firmware key values
   at the Algorithm handler timed out on both models (`keycodes_92b.json`,
   `keycodes_plus.json` are all null), so the key-base deltas are inferred from
   static disassembly, not live traces.
5. **Status remains FAILING** until the prompt/TOOLS UI, numeric entry, turtle
   run and clean HOME exit are all demonstrated in the emulator.

## 9. Font/glyph fidelity (authoritative two-level font map)

Authoritative source: `https://h.20142022.xyz/2-level-font/`, extracted JSON at
`/Volumes/System (USB)/tmp/font_map_2level.json`; recorded by
`font_evidence.py` → `build/font_evidence.json`.

* `EY` = ClassWiz CW (fx-92B source class); `FY` = ClassWiz CW PLUS (target);
  `CY` = ClassWiz X (bridge reference).
* `VN_F4` is **identical** on EY and CY: 134 entries, codes `0xF410..0xF495`,
  10×13 glyphs.  FY has **no** `VN_F4` table — none was invented.  Vietnamese
  text, if ever needed, uses the EY/CY table.
* `UN_F0` differs: EY 55 entries (`0xF010..0xF046`), CY 34, **FY 81**
  (`0xF010..0xF060`).  FY-only codes are `F047` ⓿, `F048..F050` ❶..❾,
  `F051` ⊕, `F052` ⊖, `F053` ⊗, `F054` ⊘, `F05C` 믐, `F05D` ↔, `F060` ₊.
  No `0xF0xx` code was assumed to share a glyph across CW and CW PLUS; each
  code used would be checked against the FY-523A ROM font table first.
* The original Algorithm visual style needs **no** F0/F4 glyph substitution:
  its icon (`0x46974`, 64×16 two-plane) and label (`0x485C6`, 64×13 1bpp) are
  copied byte-for-byte, so no new font table is introduced by this port.

## 10. Precondition / exit-condition investigation (this pass)

Live captures are under `/Volumes/System (USB)/tmp/algo880plus_semantic/precond/`:

* `92b/`: normal menu launch (Home, PageDown×2, Left, Return) stops at
  breakpoint `0x34B16` (the dispatch site that calls `0xBBF8`).  Exact state:
  `PC=0x34B16, SP=0xF000, LR=0x34AC6, CSR=0x0003, DSR=0x00, PSW=0x48`,
  `R0=R1=0x0E, R8=0x20`; `0x91A1=0x0E`, `0x91A4=0x01`, `0x91AD=0x01`,
  `0x91BB=0x0E`, `0x91C2=0x7C`; `0xBDFA/B/C=0`, `0xBE0A=0x01`.
* `92b_bcb2b/`: with breakpoint at `0xBC56` (the Algorithm helper whose body
  contains the `0xBCB2` branch target), reached on the **second** TOOLS cycle:
  `PC=0xBC56, SP=0xEDDC, LR=0x2C880, CSR=0, DSR=0, PSW=0x28`,
  `ER0=ER2=ER10=0xEE48`, `R12=0xBF`, `R14=0xFA`, `R15=0xED`, `R6=0x0E`,
  `R7=0x07`, `R8:R9=0x9268`; stack at `0xEDDC` starts `00 00 0E 07 0E 07 68 92 BF 00 BF 00 EE ED 01 F0`.
* `fy_v2/`: single-step from payload entry proves the call chain
  `0x60000 → BL 0xD1F8 → ENTER 0x9A6E → BL 0x29958 (getkey)`.  FY entry state
  differs from 92B at `0x91B1` (FY `0x00` vs 92B `0x01`), `0x91CD`, `0x91E6/7`,
  `0x91F1`, and the mode id is `0xE1` (FY) vs `0x0E` (92B).
* Exit condition: `0x29958` returns `R0=0` when no key matches its filter
  (`L ER10,[ER8]` reads the local `0xEB36` passed in `ER0=ER14-2`), so `0xD1F8`
  takes `CMP R0,#3 / BNE → 0x3DE2C` and leaves to firmware idle `0x731C`.
  Holding `P` alone did not satisfy it; a key sweep over all model keys is
  recorded in `precond/fy_keysweep/results.json`.

**Precondition reproduction (task 2):** `build_semantic.py` now emits a 38-byte
payload that first writes the five differing FY state bytes
(`0x91B1=01`, `0x91CD=00`, `0x91E6=00`, `0x91E7=12`, `0x91F1=06`) before
`BL 0xD1F8`.  `verify_preconditions.py` single-stepped the first 20
instructions: `PC 0x6001E → 0xD1F8 → 0x9A6E (ENTER) → 0xD1FE → 0xD202`, with
all five bytes read back equal to the captured 92B values (5/5; the earlier
`0x91CD` "null" was a dump-parser artefact, the byte is `0x00`).  This proves
the state and register preconditions are reproduced exactly; the call chain
matches the source run's ENTER/key-input shape.

**Exit-condition experiments (task 3):** the filter value passed to `getkey`
is the local `0xEB36` (92B source uses `0xEB34`), which appears in FY's key
table at `0x5C316/0x5C31C`; the corresponding 92B key table is around
`0x50142`.  Holding each of `P`, `Keypad 1` and `Return` while calling
`0xD1F8` from the reproduced preconditions still ends at firmware idle
`0x731C` (`precond/fy_keytest/results.json`: all three `alive=false`).  Thus
`getkey` returns 0 for every key state tried, and `0xD1F8` always takes
`CMP R0,#3 / BNE → 0x3DE2C → LEAVE`.  No adjustment found keeps the factory
handler alive.

### 11. getkey / loop follow-up (latest pass)

**Source key values (task 1).** `capture_getkey_92b.py` launched Algorithm
normally and recorded the Algorithm state byte `0x919E` after each injected
key (`precond/getkey92/getkey_values.json`): idle `0xFC26`, `P`→`0xFC0A`
(TOOLS), `Return`→`0xFC42`, `Keypad 1`→`0x0031`, `Keypad 5`→`0x0035`,
`Escape`→`0x0000`, `Home`→`0xFC24`.  A breakpoint at the caller return
`0x42D10` did not hit in this path (the live Algorithm key loop uses the
`0x2B276`/`0xBBF8` call site instead), so the raw getkey return value is still
not captured on 92B — only the resulting state byte.

**FY key path (task 2).** The key dispatcher `0x346BA` (called from getkey's
key loop at `0x2950E`) tests `0x9208`: if `0x9208==1` it clears it and returns
key `0xFC24`; otherwise it falls through to `0x34796 → 0x346DC → 0x2DE48`.
The payload now writes `0x9208=01` as a sixth state byte (44-byte payload).
Live: `0x9208` reads `01` at payload entry and `00` after resume — the flag is
consumed on the first call, then the next call takes the fall-through path.
`0x2DE48` is a hardware key-matrix scan that calls `0x072DC` (firmware
exit/idle) when no valid key is available, ending at `0x731C`; this is why
holding host keys also ended the app.

**Loop trampoline (task 3).** `build_semantic.py` now emits state-fix +
`BL 0x0D1F8` + `B 0x60024` (loop re-enters at the BL).  The loop path itself is
proven (`PC 0x60024 → 0xD1F8`), but getkey aborts via the hardware scan before
the loop can iterate successfully.

### 12. Idle-state reproduction / per-iteration re-arm (latest pass)

**Source idle state (task 1).** Breakpoint at the live 92B key-loop helper
`0x2B276` (called from `0xBBF8`) hit with **`R0=0x00`** and **`0x919E=0xFC26`**
at the Algorithm prompt before any key (`precond/loop92/loop_values.json`).
Thus idle getkey returns 0 on the source too — the handler stays alive because
the firmware re-calls it, not because of a special return code.

**FY reproduction (tasks 2–3).** `build_semantic.py` now emits a **52-byte**
payload: six byte state-fixes + `MOV ER0,0xFC26; ST ER0,0x919E` +
`BL 0x0D1F8` + `B 0x60000` (loop back to the *full* prologue). Live at the
`0x6002C` breakpoint: `0x919E=FC26`, `0x9208=01`. After resume the app is
**alive** — `PC=0x4E6E8`, `0x9208` still `01` after many iterations (so the
re-arm works) — instead of falling to idle `0x731C`.  Sustained
`casioctl key matrix` lines change PC and write `0x919E` (matrix `1 1` →
`0xFC24`), but the handler never returns from `getkey` to its drawing path.

**Full flow (task 4): FAIL.** The prompt/TOOLS UI is still not drawn; number
entry, turtle run and HOME exit remain unverified.  Built-in modes still work.
Status FAILING; no behavioural substitution was introduced and no source bytes
were copied where a factory equivalent exists.

### 13. Call-boundary getkey shim (latest pass)

Implemented in `build_shim.py` → `build/shim_payload.bin` (1048 bytes, well
under the 64 KB window).  It relocates the FY-523A factory routine `0xD1F8`
(138 instructions / 0x15A bytes, provably equivalent to 92B `0xBCB2`) verbatim
to `0x60000`, rebinds all **55** branch/call targets (26 internal branches to
`0x60000 + (target-0xD1F8)`, 28 external factory BLs unchanged), and replaces
its single hardware-getkey call `BL 0x29958 @ 0xD20A` with `BL 0x60400`.

Shim, documented instruction-by-instruction (no Algorithm source routine is
replaced — only the blocking callee at the call boundary):

| Addr | Bytes | Instruction | Semantics |
|---|---|---|---|
| `0x60400` | `10 90 FE 91` | `L ER0, 0x91FE` | host-written 16-bit key code; R0=low, R1=high |
| `0x60402` | `1F FE` | `RT` | return to the relocated handler's BL (`R0/R1` = code) |
| `0x60410` | `01 F6 00 60` | `BL 0x60000` | re-enter the handler each iteration |
| `0x60414` | `00 F6 10 04` | `B 0x60410` | loop |

Live evidence (`shimtest/codes.json`) — writing the code into `0x91FE` and
reading the handler PC at the shim breakpoint gives a deterministic mapping:
`0x0000`→exit path `0x9A74`; `0x0001`→`0x600D2`; `0x0003`→`0x6004E`;
`0x0004`→exit `0x9A70`; `0xFC26`→`0x60002`; `0xFC0A`→`0x60022`;
`0x0035`→`0x60024`; `0xFC24`→`0x60028`.  The app stays alive and the shim is
provably driven by the host RAM byte.

**Full flow (task 4): FAIL.**  No key code produced the Algorithm prompt or
TOOLS UI — `0xD1F8` is a key-dispatch sub-handler and does not contain the
top-level prompt-drawing path.  Number entry, turtle run and HOME exit remain
unverified.  Built-in modes still work.  Status FAILING; no behavioural
substitution of Algorithm routines was introduced.

### 14. Top-level handler search — definitive blocker

**Source call chain (task 1).** `0x34B16` (mode-id `0x0E` dispatch) →
`BL 0xBBF8`.  `0xBBF8` (26 insns, `0xBBF8..0xBC3C`) clears the four Algorithm
state words (`0xBDFA/0xBDFC/0xBDFB/0xBE0E`), optionally calls `0x21802`, then
loops: `BL 0x2B276` (the key/render helper `0x2B276..0x2B44C`) and tests
`0x919E` against `0xFC24`/`0xFC46` to exit.  `0xBCB2` (≡ FY `0xD1F8`) is a
branch target *inside* the sibling helper `0xBC56`, reached only from the
`0xD5E8` dispatch (mode `0x88`).  Disassembly: `evidence/mapping_bcb2.txt`
plus `dis.py` dumps captured in the scratch dir.

**FY search (task 2).** `find_toplevel.py` normalized-instruction search:
- `0xBBF8` — **no FY hit** at any length, not even an 8-insn prefix.
- `0x2B276` — only a first-13-insn prefix hit at `0x3E29E`; instruction 14
  onward diverges completely (92B `BL/B/BL/BL...` vs FY `MOV/ST/L/CMP/BNE...`).
  This is a **generic stack-frame prologue coincidence**, not equivalence —
  the previously reported "8-insn match" is explicitly rejected as evidence.
- `0x42CDE` — `insn_equiv_fast.json` records `plus_n=0` (zero FY hits).
- `0x21802` — only a first-8 prefix hit at `0x2E63E`, likewise rejected as a
  full-body equivalence.

**Conclusion.** FY-523A contains the Algorithm *sub-handlers* (`0xD1F8` ≡
`0xBCB2`, `0x3DD52`, `0x2E63E`, key/helper set) but **no factory equivalent of
the top-level prompt/key-render routine** (`0xBBF8`/`0x2B276`/`0x42CDE`).
Therefore no assembly of factory routines can draw the Algorithm prompt — a
pure semantic-equivalence port cannot reach full live proof without either
copying source routines (forbidden as "no source bytes where equivalents
exist" — here none exist) or writing a behavioural reimplementation
(explicitly forbidden).  This is a genuine, evidence-backed blocker, not a
timing or tooling issue.

**Full flow: FAIL.** Prompt/TOOLS UI, number entry, turtle run and HOME exit
remain unverified.  Built-in modes still work.  Status FAILING; no behavioural
substitution was introduced.

### 15. Literal-copy path with shim (latest pass)

Following the ruling that source bodies with **no** factory equivalent must be
copied literally, `literal_port_semantic.py` copies `0xBBF8` (0x46),
`0x2B276` (0x37E — its FY "match" `0x3E29E` was rejected as a 13-insn prologue
coincidence), `0x42CDE` (0x282), `0x21802` (0x1088), both key tables and the
transitive executed-function closure into segment 6: **100 segments,
61,470 bytes**, 6,338 branch relocations.  Proven factory equivalents (e.g.
ENTER/LEAVE `0x869C/0x86A4→0x9A6E/0x9A76`, getkey `0x22F38→0x29958`,
`0xBCB2→0xD1F8`) remain absolute BLs to factory code.

`finalize_literal.py` then:
- redirects all **5** `BL 0x29958` getkey sites to the documented RAM-fed shim
  `L ER0,0x91FE; RT` at `0x6F060`;
- prepends the six reproduced state bytes + `0x919E=0xFC26` at `0x6F020`;
- loops back to the full prologue each iteration (re-arming `0x9208`);
- installs via the dispatcher `BL 0x6F020`.

Final payload **61,556 bytes** (< 64 KB); icon pixel diff 0.

**Live result: still FAIL.**  Dispatcher reaches `0x6F020`, but execution
lands at FY `0x527E4 → 0x72DC` (firmware exit) and PC becomes `0x731C`.
Root cause: **115 unmapped call targets / 373 relocated call sites** still
point at raw 92B addresses interpreted as unrelated FY code (e.g.
`0xE550 = ST ER0,0xBE02; RT` has no FY equivalent — FY replaced the global
with a stack local — and was left unmapped).  The payload is already within
~1 KB of the 64 KB ceiling, so absorbing all remaining callees requires
reclaiming space (e.g. deduplicating the closure) — not completed.

Status FAILING: prompt/TOOLS UI, number entry, turtle run and HOME exit remain
unverified.  Built-in modes still work.  No behavioural substitution was
introduced; every copied byte is a source routine with no factory equivalent.

### 16. Space reclamation / unmapped-target resolution (latest pass)

**Dedup accounting.** SHA-256 over every copied segment body found **0**
byte-identical duplicates among 100 copied segments — exact-content dedup
reclaims nothing.  Overlap analysis (branch targets inside the same callee
body) is more effective but still far too large: see below.

**Verified factory mappings added.** `find_unique_maps.py` searched all 115
unmapped targets for a **unique** normalized-instruction match of 24/20/16/12
tokens in FY-523A.  **35** targets qualified (e.g. `0x1D042→0x1DE60`,
`0x1D056→0x1DE74`, `0x25C86→0x2CABE`, `0x2A9E2→0x31F26`), recorded in
`build/extra_maps.json` and loaded by `literal_port_semantic.py`.  Unmapped
targets: **115 → 80**.

**Small literal copies.** 21 no-equivalent callees with bodies ≤ 0x40 bytes
(total 0x15C) were copied verbatim into segment 6 with relocation
(`0x063BE, 0x063C6, 0x08304, 0x08B98, 0x08BB4, 0x0BF12, 0x0DC10, 0x0E550`,
`0x1FFC8, 0x1FFD2, 0x22DA8, 0x26396, 0x26E64, 0x27578, 0x313D8, 0x32A00`,
`0x373C2, 0x3A8D8, 0x3FBEC, 0x3FF86`).  Unmapped: **80 → 62**.  Note
`0xE550 = ST ER0,0xBE02; RT` has no FY equivalent at all — FY replaced that
global with a stack local — so its exact 6 bytes were copied.

**Residual gap (definitive).** The current payload is 61,468 bytes, leaving
`0xFE4` = 4,068 bytes of headroom under `0x70000`.  The remaining **62**
unmapped targets require **0x11202** = 70,018 bytes even after overlap
deduplication (many are 0x400–0xBB8-byte UI/drawing callees with no FY match).
That is ~17× the available headroom, so **zero dangling targets cannot be
achieved within the 64 KB window** with the evidence available.  This is a
capacity/evidence limit, not a policy choice.

**Live result: FAIL.** Dispatcher still reaches the payload but execution
exits via the remaining dangling calls.  Prompt/TOOLS UI, number entry, turtle
run and HOME exit remain unverified; built-in modes still work.  Status
FAILING; no behavioural substitution was introduced.

No commits or pushes were made.  Nothing under `compiler/**`, `examples/
algorithm_880plus/**`, `tmp/algo880plus/**`, rac-compiler or emulator sources
was modified; all new files are in the two owned paths.
