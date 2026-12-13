# 880 → fx-92B Secondaire: disassembly of the user-supplied 880 ROP chain + launchers

Subagent report. All new files live under `/Volumes/System (USB)/tmp/dev92b/rop880/`;
this report is the only file written outside that directory. No compiler / ROM /
model files were modified. Date: 2026-12-13.

---

## 0. Executive summary

1. All five pasted byte blobs were saved verbatim to `.bin` files with exact base
   offsets (`chain` @ `0xE330`, launcher @ `0x9268`, three additional launcher
   blobs). See §1.
2. The 120-byte chain is **token-based RAC data**, not executable code: its words
   are 4-byte gadget pointers `[addr_lo, addr_hi, 0x30|segment, variant]` plus
   interleaved data words. Disassembling the bytes linearly as nX-U8 code yields
   meaningless instructions (`addc r4,#38`, `or r0,#31`, …), confirming the words
   are consumed by the pivot as a ROP stack, not fetched as code. See §3–§4.
3. The chain contains **18 gadget/label words** and 11 data gaps. Every gadget
   word resolves to a known 880btg gadget or label; all 18 have evidence-backed
   fx-92B counterparts. A byte-for-byte `fx92b_chain_E330.bin` is produced. See §5.
4. The launcher at `0x9268` and the three extra launchers were tokenized:
   `FD 26` is the 880-family input-area trigger token; `2E E3` is the 2-byte
   backup-2 data word; `C0 75 32 30` is the pivot (`0x275C0`).
   `2E 6E 30 30` in the chain/launchers is **not** a trigger — it is the `setlr`
   gadget word for `0x06E2E`. See §6–§8.
5. Static verification: **18/18** translated gadget bodies decode to an
   equivalent normalized instruction sequence in the 92B ROM; the pivot's
   12-byte signature is unique in both ROMs. See §9.
6. Honest blockers: (a) two words in the `0x9268` launcher (`0x3D589`,
   `0x3D552`) do not decode to valid gadgets in the reference 880 ROM and cannot
   be translated; (b) the `sp=er6,pop er8` gadget (`0x21344`) in launcher variant B
   has **no 92B match** (confirmed by signature search); (c) the `BL render.ca54`
   gadget translation calls a shape-equivalent but possibly different function
   on 92B; (d) the live trigger preconditions of `FD 26` remain unresolved.
   Web search was unavailable (HTTP 402), so no external sources were used.

---

## 1. Saved byte blobs (exact bytes + offsets)

Saved by `rop880/save_blobs.py` (manifest: `rop880/blobs_manifest.json`).

| File | Base | Len | Bytes (uppercase) |
|---|---|---|---|
| `880_chain_E330.bin` | `0xE330` | 120 | `3864313030D840E3E84D3130B00300003864313040E330D8E84D3130B00300002E6E30303864313021217013607E30303864313072E6040070A430302E6E3030588931300101302F343039F0A5C130303030303030302E6E30301A8F31303864313040E330D8E84D3130B00300006C0831303EE352983230` |
| `880_launcher_9268.bin` | `0x9268` | 18 | `FD26303089D533302EE3C075323052D53347` |
| `880_launcher_varA.bin` | – | 30 | `30303047FD2630302E6E30307E7B3130A69530E3FE013030E64D31303030` |
| `880_launcher_varA_dup.bin` | – | 30 | identical to varA (user pasted it twice) |
| `880_launcher_varB.bin` | – | 30 | `FD263030E630323030D730E3E84D3130FE033030BE64313032D744133247` |

RAM warnings honoured: the chain occupies `E330..E3A8` (0x78 bytes), entirely
inside the recommended `E330..E42F` 1 KB window; no forbidden span
(`9000–9185`, `C620–C62F`, `C860–CA53`, either screen buffer) is used.

---

## 2. Decoder / encoding reference

- RAC gadget word (`compiler/src/rop.cpp:994-1030`, `docs/rop-notes/rop-580-guide.txt:2.3`):
  `[addr_lo, addr_hi, 0x30 | segment, variant]`, i.e. address `Z:YYXXH` → bytes
  `XX YY ?Z ??` (usually `?Z = 0x3Z`, `?? = 0x30`; `0x48` = branch-without-link).
- Register widths (`rop-580-guide.txt:2.1`): `ERn` = 2 bytes, `XRn` = 4 bytes,
  `QRn` = 8 bytes; a `pop <reg>` consumes that many chain bytes.
- 880 family trigger (rop_model.hpp:389-405): `FD 26`, launcher base `0x9268`,
  org `0xE330`, pivot `0x275C0`, `exec_at_main = false` (payload executes in place).
- Decoder used: `nxu16.py` (exact decoder behind `880btg/disas.txt`), via the
  existing `dev92b/rop_analysis.py` helpers.

Commands used (all read-only against ROMs):

```
cd "/Volumes/System (USB)/tmp/dev92b/rop880"
python3 save_blobs.py
python3 scan_words.py
python3 disas_deep.py > disas_deep.txt
python3 disas_stream.py 880_chain_E330.bin 0xE330 > chain_stream.txt
python3 translate_chain.py > translate_chain.txt
python3 analyze_launchers.py > launcher_analysis.txt
python3 verify_static.py > verify_static.txt
python3 find_sig.py "EA A1 1E FE 8E F2 88 90 08 00 77 80"
```

---

## 3. Raw nX-U8 disassembly of every byte (all blobs)

`disas_stream.py` decodes each blob linearly as code. The chain stream (`chain_stream.txt`,
first lines) is **not** a valid program — proof that these are RAC words/data:

```
    0  E330  addc r4, #38h     ; 38 64
    2  E332  or   r0, #31h     ; 31 30
    4  E334  l    r8, -16[bp]  ; 30 D8
    6  E336  dsr              ; 40 E3
    8  E338  xor  r13, #e8h    ; E8 4D
   10  E33A  or   r0, #31h     ; 31 30
   ...
  116  E3A4  l er8, ea+        ; 52 98
  118  E3A6  or r0, #32h       ; 32 30
```

Launcher raw streams (`launcher_streams.txt`) likewise decode to unrelated
instructions (`and r6,#fd`, `or r0,#30`, `st r5,+9[bp]`, …), e.g. the 9268 blob:

```
    0   and r6,#fdh   ; FD 26
    2   or  r0,#30h   ; 30 30
    4   st  r5,+9[bp] ; 89 D5
    6   or  r0,#33h   ; 33 30
    8   dsr           ; 2E E3
   10   cmp r5,#c0h   ; C0 75
   12   or  r0,#32h   ; 32 30
   14   l   r5,+18[fp]; 52 D5
   16   xor r7,#33h   ; 33 47
```

**Conclusion:** the bytes are not a directly-executed instruction stream. They
must be decoded through the RAC word encoding (§2). The *gadget bodies themselves*
were disassembled from both ROMs (`disas_deep.txt`, `translation_table.json`)
and are listed in §5/§6.

---

## 4. Token-based RAC words vs plain bytes

- **Yes, token-based.** Every meaningful 4-byte group satisfies the gadget-word
  encoding and resolves to a named 880 gadget/label (§5). Data words between them
  are raw 16/32-bit values (memcpy arguments, jump targets, padding).
- `FD 26` is a **2-byte input-area trigger token** (not a gadget, not a word):
  `0x26FD` lies in an erased region of the 880 ROM, and the emulator work in
  `docs/DEV92B_ROP.md:204-229` shows raw writes to `0x9268` did not trigger it.
- `2E 6E 30 30` is the **4-byte `setlr` gadget word** for `0x06E2E` (byte pattern
  `2E 6E | 30 | 30`: lo=0x2E, hi=0x6E, seg=0, variant=0x30). It is *not* a
  trigger token; it appears three times in the chain and once in launcher varA.
- `2E E3` is the 2-byte data word `0xE32E` = `backup − 2`.

---

## 5. Full chain word-by-word decode and 92B translation

Gadget marker offsets were found by scanning every byte offset for words whose
decoded address exists in `880btg/gadgets.txt` or `880btg/labels.txt`
(`scan_words.py`). Column "evidence" is from `dev92b/gadget_map.json` /
`label_map.json` (built by `translate_gadgets.py` from signature matches).

| # | Offset | Bytes | 880 addr | 880 name (kind) | fx92B addr | fx92B word bytes | Evidence | Confidence |
|---|---|---|---|---|---|---|---|---|
| 1 | E330 | `38 64 31 30` | 16438 | pop xr0 | 154E6 | `E6 54 31 30` | byte-exact, ctx=8 | HIGH |
| 2 | E338 | `E8 4D 31 30` | 14DE8 | BL memcpy,pop er4 | 13EA6 | `A6 3E 31 30` | instruction-normalized | MEDIUM |
| 3 | E340 | `38 64 31 30` | 16438 | pop xr0 | 154E6 | `E6 54 31 30` | byte-exact | HIGH |
| 4 | E348 | `E8 4D 31 30` | 14DE8 | BL memcpy,pop er4 | 13EA6 | `A6 3E 31 30` | instruction-normalized | MEDIUM |
| 5 | E350 | `2E 6E 30 30` | 06E2E | setlr | 06148 | `48 61 30 30` | instruction-normalized | MEDIUM |
| 6 | E354 | `38 64 31 30` | 16438 | pop xr0 | 154E6 | `E6 54 31 30` | byte-exact | HIGH |
| 7 | E35C | `60 7E 30 30` | 07E60 | render_bitmap (label) | 06AF0 | `F0 6A 30 30` | instruction-normalized | MEDIUM |
| 8 | E360 | `38 64 31 30` | 16438 | pop xr0 | 154E6 | `E6 54 31 30` | byte-exact | HIGH |
| 9 | E368 | `70 A4 30 30` | 0A470 | BL render.ca54 | 15ACE | `CE 5A 31 30` | instruction-normalized | MEDIUM* |
| 10 | E36C | `2E 6E 30 30` | 06E2E | setlr | 06148 | `48 61 30 30` | instruction-normalized | MEDIUM |
| 11 | E370 | `58 89 31 30` | 18958 | pop er0 | 17A1C | `1C 7A 31 30` | byte-exact | HIGH |
| 12 | E376 | `30 2F 34 30` | 42F30 | pop er8 | 3D2F2 | `F2 D2 33 30` | byte-exact | HIGH |
| 13 | E386 | `2E 6E 30 30` | 06E2E | setlr | 06148 | `48 61 30 30` | instruction-normalized | MEDIUM |
| 14 | E38A | `1A 8F 31 30` | 18F1A | buffer_clear.ca54 (label) | 17FDE | `DE 7F 31 30` | byte-exact-fingerprint | HIGH |
| 15 | E38E | `38 64 31 30` | 16438 | pop xr0 | 154E6 | `E6 54 31 30` | byte-exact | HIGH |
| 16 | E396 | `E8 4D 31 30` | 14DE8 | BL memcpy,pop er4 | 13EA6 | `A6 3E 31 30` | instruction-normalized | MEDIUM |
| 17 | E39E | `6C 08 31 30` | 1086C | pop er14 | 10078 | `78 00 31 30` | byte-exact | HIGH |
| 18 | E3A4 | `52 98 32 30` | 29852 | sp=er14,pop er14 (final stack pivot) | 24A06 | `06 4A 32 30` | byte-exact, ctx=24 | HIGH |

\* `BL render.ca54`: the 92B body at 0x15ACE disassembles `bl 0x41F54; pop pc`
while the label map puts `render.ca54` at `0x44182`. The bodies are
shape-equivalent (`BL <render-ish>; POP PC`) but the called function differs —
see §10.

### Data gaps (preserved verbatim in the translated chain)

| Offset | Bytes | Little-endian | Likely role |
|---|---|---|---|
| E334 | `30 D8 40 E3` | 0xE340D830 | XR0 argument (ER0=0xD830 dst, ER2=0xE340 src) |
| E33C | `B0 03 00 00` | 0x3B0 | ER4 length = 944 for preceding memcpy |
| E344 | `40 E3 30 D8` | 0xD830E340 | reverse copy (src 0xD830 → dst 0xE340) |
| E34C | `B0 03 00 00` | 0x3B0 | length 944 |
| E358 | `21 21 70 13` | 0x13702121 | argument data |
| E364 | `72 E6 04 00` | 0x4E672 | argument data |
| E374 | `01 01` | 0x101 | 2-byte ER0 argument after pop er0 |
| E37A | `39 F0 A5 C1 30 30 30 30 30 30 30 30` | 0x3030303030303030c1a5f039 | data/padding block |
| E392 | `40 E3 30 D8` | 0xD830E340 | reverse copy args |
| E39A | `B0 03 00 00` | 0x3B0 | length 944 |
| E3A2 | `3E E3` | 0xE33E | 2-byte value consumed by pop er14 (jump target area) |

Interpretation: the first two `pop xr0` / `BL memcpy` pairs and the later one
copy 944 bytes between `0xE340` and `0xD830` (a relocate/swap step), then set up
rendering (`setlr`, `render_bitmap`, `BL render.ca54`, `buffer_clear.ca54`), and
finally pivot the stack with `sp=er14,pop er14`.

### fx92B-equivalent chain (complete — no gadget missing)

`rop880/fx92b_chain_E330.bin`, 120 bytes, at `0xE330`:

```
E6543130 30D840E3 A63E3130 B0030000 E6543130 40E330D8 A63E3130 B0030000
48613030 E6543130 21217013 F06A3030 E6543130 72E60400 CE5A3130 48613030
1C7A3130 0101F2D2 333039F0 A5C13030 30303030 30304861 3030DE7F 3130E654
313040E3 30D8A63E 3130B003 00007800 31303EE3 064A3230
```

---

## 6. Gadget body disassembly evidence (both ROMs)

Representative bodies; full output in `rop880/disas_deep.txt` and
`rop880/translation_table.json`. Normalized sequences match in all 18 cases.

```
pop xr0        880:16438  POP XR0; POP PC                 92B:154E6  POP XR0; POP PC
BL memcpy      880:14DE8  BL 0x34AC2; POP ER4; POP ER4; POP PC
               92B:13EA6  BL 0x300DE; POP ER4; POP ER4; POP PC     (0x300DE = memcpy)
setlr          880:06E2E  BL 0x06E7E; POP PC             92B:06148  BL 0x06198; POP PC
render_bitmap  880:07E60  BL 0x08AAA; ADD SP,#+8; POP PC  92B:06AF0  BL 0x07CAA; ADD SP,#+8; POP PC
BL render.ca54 880:0A470  BL 0x46334; POP PC             92B:15ACE  BL 0x41F54; POP PC   (*)
pop er0        880:18958  POP ER0; POP PC                92B:17A1C  POP ER0; POP PC
pop er8        880:42F30  POP ER8; POP PC                92B:3D2F2  POP ER8; POP PC
buffer_clear   880:18F1A  PUSH QR0; PUSH EA; MOV ER4,#0;… 92B:17FDE  PUSH QR0; PUSH EA; MOV ER4,#0;…
pop er14       880:1086C  POP ER14; POP PC               92B:10078  POP ER14; POP PC
sp=er14,pop er14 880:29852 MOV SP,R0; POP ER14; POP PC   92B:24A06  MOV SP,R0; POP ER14; POP PC
pivot          880:275C0  MOV SP,R0; POP ER14; POP PC; L R0,+8[ER8]; CMP R0,R7
               92B:22856  MOV SP,R0; POP ER14; POP PC; L R0,+8[ER8]; CMP R0,R7
```

---

## 7. Launcher decode (token stream and translation)

Full machine-readable detail: `rop880/launcher_analysis.json` /
`launcher_analysis.txt`.

### 7.1 Known 880 common launcher (control)

| Off | Bytes | Kind | Meaning |
|---|---|---|---|
| 0 | `FD 26` | trigger | input-area trigger token |
| 2 | `2E E3` | data | `0xE32E` = backup−2 |
| 4 | `C0 75 32 30` | gadget | pivot `0x275C0` → fx92B `0x22856` = `56 28 32 30` |

Translated: **`FD 26 2E E3 56 28 32 30`** (matches the previously derived
`fx92b/launcher.json`).

### 7.2 User launcher at 9268

| Off | Bytes | Kind | Meaning / translation |
|---|---|---|---|
| 0 | `FD 26` | trigger | same trigger token |
| 2 | `30 30` | data | `0x3030` prefix |
| 4 | `89 D5 33 30` | unmapped | decodes to `0x3D589`, which in the reference 880 ROM is garbage (`sra r14,r15; bal 0x3D571; …`) — not a gadget |
| 8 | `2E E3` | data | backup−2 |
| 10 | `C0 75 32 30` | gadget | pivot → `56 28 32 30` |
| 14 | `52 D5 33 47` | unmapped | `0x3D552`, variant `0x47` (nonstandard); body `pop pc; push lr; …` is not a gadget terminator |

Translated (only the pivot word changed):
`FD 26 30 30 89 D5 33 30 2E E3 56 28 32 30 52 D5 33 47`.
**Two words remain untranslatable** — see §10.

### 7.3 Additional launcher variant A (and its duplicate)

| Off | Bytes | Kind | Meaning / translation |
|---|---|---|---|
| 0 | `30 30 30 47` | data | program-line prefix (`0x47` likely a token/terminator) |
| 4 | `FD 26` | trigger | same |
| 6 | `30 30` | data | prefix |
| 8 | `2E 6E 30 30` | gadget | `setlr 0x06E2E` → `0x06148` = `48 61 30 30` |
| 12 | `7E 7B 31 30` | gadget | `pop qr0 0x17B7E` → `0x16C66` = `66 6C 31 30` |
| 16 | `A6 95 30 E3` | data | `0xE33095A6` (pointer/length pair) |
| 20 | `FE 01` | length marker | RAC code 01 → 0x01FE bytes |
| 22 | `30 30` | data | padding |
| 24 | `E6 4D 31 30` | gadget | `0x14DE6` = `push er4; BL memcpy; pop er4; pop er4; pop pc` → 92B `0x13EA4` = `A4 3E 31 30` (signature-backed here: 92B bytes `5E F4 01 F3 DE 00 1E F4 1E F4 8E F2`, two hits `13EA4/13EB8`; `0x300DE` = memcpy) = `A4 3E 31 30` |
| 28 | `30 30` | data | filler |

Translated: `30 30 30 47 FD 26 30 30 48 61 30 30 66 6C 31 30 A6 95 30 E3 FE 01 30 30 A4 3E 31 30 30 30`.

### 7.4 Additional launcher variant B (580-style copy-chung shape)

| Off | Bytes | Kind | Meaning / translation |
|---|---|---|---|
| 0 | `FD 26` | trigger | same 880-family trigger |
| 2 | `30 30` | data | prefix |
| 4 | `E6 30 32 30` | gadget | `pop xr0 @ 0x230E6` → `0x154E6` = `E6 54 31 30` (instruction-normalized; 92B has 8 `pop xr0; pop pc` bodies, table maps `154E6`) |
| 8 | `30 D7 30 E3` | data | dest `0xD730`, src `0xE330` |
| 12 | `E8 4D 31 30` | gadget | `BL memcpy,pop er4` → `A6 3E 31 30` |
| 16 | `FE 03` | length marker | code 03 → 0x03FE bytes |
| 18 | `30 30` | data | padding |
| 20 | `BE 64 31 30` | gadget | `pop er6 0x164BE` → `0x1556C` = `6C 55 31 30` |
| 24 | `32 D7` | data | `0xD732` = dst−2 |
| 26 | `44 13 32 47` | gadget **UNMAPPED** | `sp=er6,pop er8 @ 0x21344`, variant `0x47`; **no 92B body exists** |

Translated (last word preserved verbatim):
`FD 26 30 30 E6 54 31 30 30 D7 30 E3 A6 3E 31 30 FE 03 30 30 6C 55 31 30 32 D7 44 13 32 47`.

---

## 8. Comparison with the already-analysed launchers

| Feature | 880 common (known) | fx92B common (derived) | User 9268 | varA | varB |
|---|---|---|---|---|---|
| Trigger | `FD 26` | `FD 26` (unchanged) | `FD 26` | `FD 26` | `FD 26` |
| Data word | `2E E3` (backup−2) | `2E E3` | `2E E3` + extra `30 30` | many | many |
| Pivot word | `C0 75 32 30` @0x275C0 | `56 28 32 30` @0x22856 | same pivot | none (setlr-style) | none |
| Extra gadgets | none | none | 2 unmapped words | setlr, pop qr0, push-er4-BL-memcpy | pop xr0, BL memcpy, pop er6, unmapped sp=er6 |
| Translation completeness | full | full | partial (2 words) | full | partial (1 word) |

Semantics of the known launcher: `FD 26` makes the input-area interpreter treat
the following bytes as a gadget call; the 2-byte data word sets `r0 = 0xE32E`;
the pivot `mov sp,r0; pop er14; pop pc` installs the ROP stack and redirects into
`0xE330`. Execution is in place (no BL-memcpy copy) on the 880 — unlike the 580
family. The same shape was carried to 92B by matching the 12-byte pivot
signature (§9).

The user's `0x9268` launcher keeps the same pivot but wraps it with two extra
words that are not gadgets in the reference 880 ROM — likely input-area tokens
or gadgets from a different firmware revision. varA/varB are chung-style
launchers (copy + branch) that use `FD 26` as their trigger and 880 gadget
addresses; their gadget words translate as in §7.3/§7.4.

---

## 9. Static verification

`verify_static.py` → `rop880/verify_static.txt`:

- **18/18** chain gadget bodies produce equal normalized instruction sequences
  in the 92B ROM at the translated addresses (see §6). Only branch/call targets
  differ, as expected (e.g. `BL 0x34AC2` → `BL 0x300DE`, both memcpy).
- Pivot 12-byte signature `EA A1 1E FE 8E F2 88 90 08 00 77 80`:
  exactly one hit in each ROM (`0x275C0` 880, `0x22856` 92B).
- Chain range `E330..E3A8` lies inside `E330..E42F`; no forbidden RAM span hit.
- `sp=er6,pop er8` (`0x21344`, body `6A A1 1E F8 8E F2`) has **zero** hits in
  the 92B ROM (exact and within-8-byte normalized search), confirming it is
  genuinely missing rather than merely unmapped.
- `sp=er14,pop er14` (880 `0x29852` = pivot-like body) is byte-exact at
  92B `0x24A06` (bp=24, ctx=24).

---

## 10. Missing gadgets / honest blockers for live execution

1. **`0x3D589` and `0x3D552`** (user `0x9268` launcher, offsets 4 and 14): no
   gadget/label in any model table; disassembly in the reference 880 ROM is not a
   gadget body. Cannot be translated without evidence. They were preserved
   verbatim.
2. **`0x21344` `sp=er6,pop er8`** (varB): no 92B body — confirmed by signature
   search. varB is therefore **not** fully translatable.
3. **`BL render.ca54` semantics**: the translated 92B gadget `0x15ACE` calls
   `0x41F54`, whereas the label-mapped `render.ca54` is `0x44182`; no 92B body
   `BL 0x44182; POP PC` exists. The translation is shape-correct but the exact
   rendered output may differ. Flagged MEDIUM*.
4. **Trigger preconditions**: as documented in `docs/DEV92B_ROP.md:204-229`,
   writing `FD 26 …` into `0x9268` on the live emulator did not make the pivot
   fire (SP changed but PC returned to idle `0x611A`). The exact input-area token
   format / buffer-overflow state that makes `FD 26` a trigger is still unknown;
   this applies unchanged to fx-92B. All results here are **static** only.
5. **Web research unavailable** (HTTP 402 on both queries), so no external
   92B-specific ROP write-ups could be consulted; conclusions rely on the local
   ROMs, tables, and prior dev92b work.
6. `VAR` segment-nibble ambiguity: gadget words whose third byte is `0x3Z` are
   unambiguous here because every such word matched a named 880 gadget; data
   words with incidental `0x30 0x30` tails were verified as data by the gaps.

---

## 11. Deliverables index

| Path | Contents |
|---|---|
| `rop880/save_blobs.py`, `blobs_manifest.json` | verbatim blobs + manifest |
| `rop880/880_chain_E330.bin`, `880_launcher_9268.bin`, `880_launcher_varA.bin`, `880_launcher_varA_dup.bin`, `880_launcher_varB.bin` | saved input bytes |
| `rop880/scan_words.py` | gadget-word scanner (structure discovery) |
| `rop880/disas_addrs.py`, `disas_deep.py`, `disas_deep.txt` | gadget-body disassembly, both ROMs |
| `rop880/disas_stream.py`, `chain_stream.txt`, `launcher_streams.txt` | raw instruction-stream disassembly of all bytes |
| `rop880/translate_chain.py`, `translate_chain.txt`, `translation_table.json` | word decode + translation evidence |
| `rop880/fx92b_chain_E330.bin` | **fx92B-equivalent 120-byte chain** |
| `rop880/find_sig.py`, `find_bl.py` | signature/look-up helpers (extra evidence) |
| `rop880/analyze_launchers.py`, `launcher_analysis.txt`, `launcher_analysis.json` | launcher tokenization + translated launchers |
| `rop880/verify_static.py`, `verify_static.txt` | static verification (18/18) |
| `DEV92B_ROP_880_ANALYSIS.md` | this report |

---

## 12. Conclusion

Every byte of the user's 880 payload was saved, scanned, and decoded. The chain
is a token-based RAC stack: 18 gadget words (all map to fx-92B with evidence) and
11 data gaps, producing a complete `fx92b_chain_E330.bin` at `0xE330`. The known
launcher translates cleanly to `FD262EE356283230`. The user's `0x9268` launcher
translates only in its pivot word; two extra words are not gadgets in the
reference ROM. Variant A translates fully with an additional signature-backed
`0x14DE6 → 0x13EA4` mapping. Variant B is blocked by the missing
`sp=er6,pop er8` gadget. `FD 26` remains the shared CWII trigger token and
`2E 6E 30 30` is the `setlr` gadget — not a trigger. All translated addresses
were verified by disassembling the 92B ROM; live execution remains unproven
because the trigger's input-area preconditions are unresolved.
