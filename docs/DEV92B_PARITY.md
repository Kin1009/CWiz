# CY‑23D Hex Editor ↔ fx‑92B DEV fork — feature parity and hold-repeat

Status: **verified with live emulator evidence**; emulator-control caveats noted.

## Feature matrix

| CY‑23D feature | 92B DEV fork | Evidence |
|---|---|---|
| 4 data rows, address + 8 hex bytes | ✅ | `…/dev92b/live/t2-base-z.png`, `…/parity/03-jump-9000-z.png` |
| Inverse-video selected cell | ✅ | same screenshots (white-on-black digit pair) |
| Left / right / up / down cursor | ✅ | `…/dev92b/live/h4-editor-z.png` → `h6-right2-z.png`; status `pos:` moves |
| Hex digit entry + nibble preview | ✅ | `…/parity/04-write-AB-z.png` (status shows typed nibble) |
| DEL backspace | ✅ | `…/parity/05-after-del-z.png` |
| OPTN menu (Jump / Mode / Hold) | ✅ | `…/dev92b/live/h2-optn-z.png`, `…/dev92b/live/inj-menu-z.png` |
| Jump to arbitrary address | ✅ | `…/parity/03-jump-9000-z.png` — rows `9000/9008/9010/9018` |
| Injection mode: address + value display | ✅ | `…/dev92b/live/inj-screen-z.png` |
| Injection mode real `poke()` writes | ✅ | `…/parity/08-inject-write-CD-z.png`, RAM read shows written byte |
| Injection mode auto-increment after write | ✅ | same screenshots; address advances |
| Clean HOME exit | ✅ | `…/parity/13-home-exit-z.png` — "Bye" |
| Execute ROP | ⚠️ intentionally n/a | CWII is nX‑U8/100; the verified CY‑23D pivot is U16-only. Menu shows `3. ROP: n/a CWII`. |
| Firmware menu-state restore | ⚠️ intentionally n/a | CWII builds are plain flat programs; no firmware app state to restore. |
| **Hold-repeat (new)** | ✅ | see below |

## Hold-repeat implementation (both forks)

Added to `examples/cwapplink/hex_editor_580_patch.cwiz` and
`examples/dev92b/hex_editor_92b_dev.cwiz`:

- Globals `holdCount`, `holdDelay = 20`, `holdRate = 5`, `holdNormal = 1`.
- `isNavKey(c)` / `navHoldAction(c)` share one code path between a tap and a
  repeated action. In injection mode left/right step `injAddr`, up/down change
  `injValue`; in normal mode they move the cursor.
- New OPTN item **5. Hold: ON/OFF** toggles normal-mode hold. Injection mode
  always repeats regardless of the toggle.
- On a new key press `holdCount = 0`; while the same nav key is still reported
  by `key()`, every 5th loop after the 20th loop repeats the action
  (~200 ms initial, ~50 ms interval when `delay_ms(10)` is accurate).

`ticks()` was evaluated first but hangs in `__tm0_read` on this CWII emulator
(app PC frozen at `0x32E4`), so loop-count timing was kept.

## Hold verification

Raw matrix lines were held with `casioctl key matrix <ki> <ko> press`
(mappings verified in `DEV92B_KEYMAP.md`):

| Test | Holding | Result | Evidence |
|---|---|---|---|
| Normal Right 5 s | matrix (6,4) | `pos 0000 → 0008` (8 cells) | `…/live/hz-right5-z.png` |
| Normal Down 4 s | matrix (5,3) | scrolled from `0000` to `0054` | `…/live/hz-down4-z.png` |
| Injection Right 3 s | matrix (6,4) | `Address 006C → 007A` (+14) | `…/live/inj-hold-right-z.png` |
| Injection Up 3 s | matrix (7,3) | `Value 11 → 31` (+32) | `…/live/inj-hold-up-z.png` |
| Injection Left 3 s | matrix (6,2) | `Address 90B4 → 90A2` | `…/parity/09-inject-hold-left-z.png` |
| Normal Right 3 s, Hold **OFF** | matrix (6,4) | `pos 0c → 0d` (single step only) | `…/parity/12-hold-off-after-right-z.png` |

## LCD row fix

CWII VRAM row 0 is reserved for firmware status icons. Both DEV sources now
offset app text by `ROW0 = 8` in `print_ram()` and in the raw inverse-cell /
clear-row writes. Before the fix the top text row was cropped; after it, the
editor and keytest both show all rows (verified in `…/dev92b/live/editor-shifted-z.png`).

## Emulator-control caveats (honest)

- `casioctl key press <name>` is a momentary pulse; `key hold <name> <ms>`
  presses then schedules a release. Neither truly sustains a matrix line, so
  holds were driven with `key matrix … press`.
- Holding a host key for several hundred ms produces host auto-repeat events,
  which can advance the cursor before a discrete menu selection is decoded.
  The parity screenshots therefore show feature *presence*; exact counts are
  taken from the matrix-hold table above.
- `casioctl read` sometimes returns empty on a freshly launched session; RAM
  writes were confirmed both on the LCD and by successful `read` samples where
  available.
- ROP cannot be exercised on CWII (U8 vs U16); this is a target limitation,
  not a missing feature.

## Build / regression

```
wizc --target 880 -o hex_editor_92b_dev.bin examples/dev92b/hex_editor_92b_dev.cwiz
wizc --target 880 -o keytest_92b_dev.bin   examples/dev92b/keytest_92b_dev.cwiz
wiztests: 923 checks, 0 failures
```
