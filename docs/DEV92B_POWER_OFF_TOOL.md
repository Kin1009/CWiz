# fx-92B Secondaire (CWII) power-off screen tool — results

Date: 2026-12-12. This was a read-only investigation of the source ROM; all writes
were to copies under `/Volumes/System (USB)/tmp/dev92b/`.

## 1. Deliverables / exact paths

| Item | Path | Status |
|---|---|---|
| CLI tool | `/Volumes/Code/Wiz/tools/cwii_rom_tool.py` | written, working (`identify`, `scan`, `disasm`, `patch`, `verify`) |
| Work dir | `/Volumes/System (USB)/tmp/dev92b/` | created |
| Source ROM copy | `/Volumes/System (USB)/tmp/dev92b/92b-original.bin` | copy of the ROM described below; SHA-256 `3c5b26a5…b20e06` |
| Patched ROM (PNG art) | `/Volumes/System (USB)/tmp/dev92b/92b-poweroff-final.bin` | produced, checksum repaired |
| Descriptor | `/Volumes/System (USB)/tmp/dev92b/92b-poweroff-final.desc.json` | produced |
| Rendered screen (round-trip from ROM bytes) | `/Volumes/System (USB)/tmp/dev92b/92b-poweroff-final-render.png` | produced, visually matches input art |
| Sample art | `/Volumes/System (USB)/tmp/dev92b/poweroff-art.png` | 192×63 test image |
| Disassembly evidence | `/Volumes/System (USB)/tmp/dev92b/92b-shutdown-final-disasm.txt` | generated routine decoded with the exact nX-U16 decoder |
| Signature report | `/Volumes/System (USB)/tmp/dev92b/scan-92b.json` | produced |
| Text-mode patch | `/Volumes/System (USB)/tmp/dev92b/92b-poweroff-text.bin` (+ `.desc.json`, `-render.png`) | produced |
| Second-ROM test | `/Volumes/System (USB)/tmp/dev92b/FX92B-poweroff.bin` (+ `.desc.json`, `-render.png`) | produced from `/Volumes/Code/PicoEASE-build/FX92B.BIN` |
| Hook mechanism test | `/Volumes/System (USB)/tmp/dev92b/92b-hook-mechanism-test.bin` | mechanism test only — see §6 |

## 2. ROM discovery (evidence)

- Canonical fx-92B ROM: `/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/rom.bin`
  (1,048,576 B = `0x100000`). SHA-256 before and after all work:
  `3c5b26a5518326db72882d2f7cb9c394f33b3ee5b9a23b9aff71a33112b20e06` — **unmodified**.
  Same path/size/hash prefix is documented in
  `/Volumes/System (USB)/tmp/cwmac/PORTING_STRATEGY.md` (SOURCE row).
- Companion files in that model dir: `config.bin`, `config.json`, `interface.png`, `ram.dmp`.
  `config.json` reports `large_model = false`, `ml620_mirroring = false`.
- Second reference: `/Volumes/Code/PicoEASE-build/FX92B.BIN` (393,216 B = `0x60000`).
  SHA-256 `6808e77a4bd75636696ac0b18093ab2af9a74417ac8e32bc003ab4fb36e43574`.
  It is byte-for-byte the first `0x60000` of the 1 MB ROM (verified).
- Filesystem scan for ROM headers (LE word `0xF000` at offset 0, size ≥ `0x40000`)
  found many CW/CWII candidates; the two fx-92B images above are the relevant ones.
- Both images identify as **CWII**: `spinit = 0xF000`, size `> 0x40000` (site rule),
  version string `EY-007A ` followed by LE16 checksum word `0x6930`; computed checksum
  `0x6930` = stored value → OK. Version/checksum were located by structure (printable
  8-byte string + matching checksum word), not a hardcoded offset; the 1 MB image has
  mirrors at `0x5FFEE`, `0x71FEE`, `0xF1FEE` and the tool selects the canonical lowest.

## 3. Verified findings from https://t.20142022.xyz/

Site accessible; fetched `https://t.20142022.xyz/` (HTML) and
`https://t.20142022.xyz/main.js`. Exact findings (line numbers refer to the fetched
`main.js`):

1. **CWII detection** — L11: `is_cwii = rom.length > 0x40000;`; L221: `spinit =
   view.getUint16(0, true)`; L231–239: `0xF000` + size `> 0x40000` ⇒ `CWII` (minimum
   `0x60000`), checksum word at `0x5FFF6`; L239: `dsum_location = 0x5fff6`.
   Checksum is word-wise little-endian subtraction (L≈207: `calc_js`) over
   `[0,0xFC00)` and `[0x10000,0x5FFF6)`, masked to 16 bits. **Confirmed on both
   fx-92B images** (stored `0x6930`, computed `0x6930`).
2. **KBD Patcher / shutdown screen** — L1724–1725: `"cw2kbd by telecomadm1145"`,
   `"Emulator rom keyboard patcher"`; L1795–1798: if a PNG is supplied,
   `const bs = 0x5cc70;` then `set3_js(bs + 0x10, bs + 0x10 + 0x5ea, 192, 63, shutdownImage);`.
   L1800–1803: descriptor at `bs`: LE32 pointer to plane2 (`bs+0x10+0x5ea`), LE32
   pointer to plane1 (`bs+0x10`), then bytes `[0,0,192,63]`.
   L1809: the shutdown routine (`shutdown_func_str`) loads the descriptor, calls
   `bit_blit` and `render_copy`, `delay`, masks keys (`ki_mask_0`, `ko_0`) and branches
   to `sleep`. L1810: routine written at `shutdown_ = 0x5cbb0`. L1814/1820: the call is
   wired by patching `wait_key + 0x9C` with `BL shutdown`.
3. **Pixel encoding (L1910–1949 `set3_js`)** — 192×63, two 1-bit planes, 24 bytes/row;
   `b = red >> 6` (0..3); grey MSB bit from `b & 2` → plane2, LSB from `b & 1` → plane1;
   a set bit means darker; reconstructed grey is `255 - ((p2?2:0)+(p1?1:0))*85`
   (same formula used by the site's `composeMainMenuImage`). Our encoder/decoder
   reproduce this exactly (round-trip PNG verified).
4. **Signature-driven discovery** — the site locates every function by byte patterns
   with `??` wildcards (`findSignature`, L≈708), e.g. `delay`
   `CE F8 05 F2 91 A0 0A F0 35 C8`, `sleep` `0C F0 14 F0 30 90 ... 1F FE`,
   `animate` `CE F8 01 ?? ?? ?? 20 8A ... C0 90` with `bit_blit =
   extractBranch(animate_func + 0x29)` (L1762–1763). Our tool imports these patterns.
5. **Checksum repair** — L≈330: writes the recomputed word at `0x5FFF6` and, for CWII,
   mirrors `0x5E000..0x60000` to `0x70000..0x72000`.

Important site caveats found by testing:
- `bit_blit = extractBranch(animate + 0x29)` is **off by one for EY-007A**: the 40-byte
  signature ends at `+0x28`, where the BL `01 F0 AA 7C` encodes target `0x7CAA` (a real
  function). The site's `+0x29` yields `0xA087C`, which is all-zero flash. Our tool scans
  a small window for the BL and validates that the target contains real code; it records
  the deviation in the descriptor.
- The site's plane-2 pointer uses `+0x5EA` (1514), but 24×63 = 1512 (`0x5E8`). Our tool
  uses the exact 1512 and writes self-consistent pointer values, so the descriptor works.
- `render_copy` (`CE F8 <BL enter> FA E1 00 88 00 00 11 90 FC 91 10 90 08 92`) is not
  present in EY-007A; the generated routine omits that call. `tick` is present but three
  immediate bytes differ from the site pattern (found at `0x337F0` with a relaxed
  signature); `loading_icon` and `memcpy_far` are also absent. `emu_scan_key_1` and
  `wait_key` (needed by the site's keyboard-patch wiring) are absent.

## 4. Tool behaviour and commands

Tool: `/Volumes/Code/Wiz/tools/cwii_rom_tool.py` (Python 3, stdlib + Pillow for images).
Disassembly imports the **exact** decoder from
`/Volumes/Code/Wiz/firmware-re/fx580/tools/nxu16.py` (`decode`, `format_exact`), with
`--decoder DIR` override. Address rule: every address is either discovered from a cited
signature, or an explicitly labelled site scratch destination (`0x5CBB0`, `0x5CC70`)
that is re-verified to be erased `0xFF` before writing. No other ROM constants are used.

```bash
T=/Volumes/Code/Wiz/tools/cwii_rom_tool.py
cd "/Volumes/System (USB)/tmp/dev92b"

python3 $T identify 92b-original.bin
python3 $T scan 92b-original.bin --json scan-92b.json
python3 $T disasm 92b-original.bin 3:37F0 --count 16       # relaxed-match tick()
python3 $T disasm 92b-poweroff-final.bin 5:CBB0 --count 24 # generated shutdown routine

python3 $T patch 92b-original.bin -o 92b-poweroff-final.bin \
    --image poweroff-art.png --descriptor 92b-poweroff-final.desc.json
python3 $T patch 92b-original.bin -o 92b-poweroff-text.bin \
    --text 'BYE!\nCWII 92B' --descriptor 92b-poweroff-text.desc.json
python3 $T verify 92b-poweroff-final.bin \
    --descriptor 92b-poweroff-final.desc.json \
    --render-back 92b-poweroff-final-render.png
```

`patch` refuses to overwrite its input and refuses an input under `/Applications`.
It accepts `--image-addr`, `--func-addr` and `--hook-addr` overrides. With no
`--hook-addr`, it only installs a hook when the site's `wait_key` signature is found.
Output sidecar includes source/output hashes, all discovered function addresses, raw
descriptor and routine bytes, the warning list, and the source URLs.

## 5. Verification results

- `identify` on both 92B images: `CWII`, `EY-007A `, checksum `0x6930` OK.
- `scan` signature hits on the 92B ROM (all from the site): `enter 0x869C`,
  `delay 0x60DA`, `sleep 0x6170`, `ki_mask_0 0x424F2`, `ko_0 0x61B8`,
  `ki_mask_0xff 0x34B3A`, `is_key_available 0x61C0`, `exit 0x86A4`,
  `animate 0x2FD54` ⇒ `bit_blit 0x7CAA` (BL at `0x2FD7C`), `tick 0x337F0` (relaxed),
  `get_kiko_emu 0x40162`, `language_lut 0x2B1B6`, `menu 0x22FCA`,
  `font_ne_00 0x27243`, `font_ne_fx 0x2715C`, `mul 0x25E24`.
- Patched ROM `92b-poweroff-final.bin`: SHA-256
  `edd10f91f866d1ed3a8a52baf8b737faa5f2fe0b6482fd1fcc5ac0f24341e16c`;
  descriptor at `0x5CC70` = `68 d2 05 00 80 cc 05 00 00 00 c0 3f`
  (plane2 `0x5D268`, plane1 `0x5CC80`, 192×63); routine at `0x5CBB0`;
  checksum recomputed to `0xBE8A` and verified OK. `verify` confirms descriptor and
  routine bytes match and renders the embedded image back to PNG correctly.
- Generated routine decoded with the exact decoder calls
  `BL 0x07CAA` (bit_blit), `BL 0x060DA` (delay), `BL 0x0424F2` (ki_mask_0),
  `BL 0x061B8` (ko_0), `B 0x06170` (sleep).
- Same workflow succeeded on the `0x60000` reference ROM (`FX92B-poweroff.bin`,
  checksum `0x9F29`, descriptor/routine verified).
- `--hook-addr` mechanism test: `01 f5 b0 cb` written at `0x5D000` = `BL 0x5CBB0`.
- Structural scan for a *native* 192×63 two-plane descriptor in the stock ROM found
  zero candidates (`newlines`: no `00 00 C0 3F`, no LE/BE 16-bit 192/63 variants), so
  there is no existing stock power-off bitmap to swap; the site's patcher creates one.

## 6. Honest blockers / limitations

1. **No live activation on EY-007A yet.** The site's `wait_key` signature (and the
   `emu_scan_key_1` chain it depends on) does not match this firmware, so `patch` writes
   image + descriptor + routine but cannot automatically install the shutdown call.
   The patched ROM therefore contains the new power-off screen data, but it will not
   appear until an activation point is supplied via `--hook-addr` (external evidence
   required). The hook byte-write mechanism itself is verified (§5).
2. **No emulator screenshot of the displayed screen.** Because of (1), a live capture
   of the power-off image was not produced. The PNG evidence is a faithful decode of
   the bytes actually stored in the ROM, not a photograph of an emulator display.
3. **`render_copy` omitted.** Its site signature is absent, so the routine only calls
   `bit_blit` + `delay` before sleeping; whether that alone refreshes the physical LCD
   needs emulator/hardware confirmation.
4. **Site patterns are partly stale** for this firmware version (`tick`, `bit_blit`
   offset, `render_copy`, `loading_icon`, `memcpy_far`, missing `wait_key`). The tool
   compensates where it can with validated relaxed signatures and records deviations;
   it does not claim the site's full keyboard patcher works unchanged on 92B.
5. The `0x5CBB0`/`0x5CC70` destinations are site-published constants, not
   signature-discovered; they were verified erased in both test ROMs before use.

## 7. Sources

- `https://t.20142022.xyz/` — CW2 Web Tools UI (Font Editor, Local Strings Editor,
  Main Menu Editor, KBD Patcher with "Optional Shutdown Image (PNG)", ROM Information,
  ROM Checksum Calculator).
- `https://t.20142022.xyz/main.js` — all algorithms and signatures quoted above.
- `/Volumes/Code/Wiz/firmware-re/fx580/tools/nxu16.py` — exact nX-U16/100 decoder.
- `/Volumes/System (USB)/tmp/cwmac/PORTING_STRATEGY.md` — independent ROM path/hash evidence.
- `/Volumes/System (USB)/tmp/RopCwappEmu.app/Contents/Resources/docs/wiz/CWAPP.md` lines
  416–418 — stock OFF path is LCD off/FCON clear/interrupts masked/STOPACP/STOP (i.e.
  no stock shutdown bitmap), which corroborates the "no native screen found" result.
