# fx-92B Secondaire — complete key-code map (live keytest)

Status: **verified**. Every key on the fx-92B Secondaire model was pressed in a
live `keytest_92b_dev.cwiz` image and the code displayed on the LCD was read
from a screenshot. Evidence: `/Volumes/System (USB)/tmp/dev92b/keymap/keymap-sheet.png`
(47-key contact sheet, one tile per key), raw screenshots in the same directory.

The host key name and host code come from `casioctl key list`; the **app code**
is the value returned by `key()` (the CWII / `KEY_CONSTS` scan index). They
agree exactly with `compiler/src/wiz.cpp` `KEY_CONSTS`.

## Full map

| Host key | Host code | App `key()` code | Wiz constant / meaning |
|---|---|---|---|
| Keypad 7 | 0x02 | 0x3D | K_7 |
| Keypad 8 | 0x12 | 0x35 | K_8 |
| Keypad 9 | 0x22 | 0x2D | K_9 |
| Backspace | 0x32 | 0x25 | K_DEL |
| Space | 0x42 | 0x1D | K_AC |
| Keypad 4 | 0x01 | 0x3E | K_4 |
| Keypad 5 | 0x11 | 0x36 | K_5 |
| Keypad 6 | 0x21 | 0x2E | K_6 |
| Keypad \* | 0x31 | 0x26 | K_MUL |
| Keypad / | 0x41 | 0x1E | K_DIV |
| Keypad 1 | 0x00 | 0x3F | K_1 |
| Keypad 2 | 0x10 | 0x37 | K_2 |
| Keypad 3 | 0x20 | 0x2F | K_3 |
| Keypad + | 0x30 | 0x27 | K_PLUS |
| Keypad - | 0x40 | 0x1F | K_MINUS |
| Keypad 0 | 0x64 | 0x0B | K_0 |
| Keypad . | 0x63 | 0x0C | K_DOT |
| / | 0x62 | 0x0D | K_SCI |
| Right Shift | 0x61 | 0x0E | K_FORMAT |
| Return | 0x60 | 0x0F | K_EXE |
| A | 0x04 | 0x3B | K_X — **x** |
| S | 0x14 | 0x33 | K_FRAC — **frac** |
| D | 0x24 | 0x2B | K_SQRT — **sqrt** |
| J | 0x34 | 0x23 | K_POWER — **x^t** |
| K | 0x44 | 0x1B | K_SQUARED — **x²** |
| L | 0x54 | 0x13 | K_LOGAB — position of **;** |
| Z | 0x03 | 0x3C | K_ANS |
| X | 0x13 | 0x34 | K_SIN |
| C | 0x23 | 0x2C | K_COS |
| B | 0x33 | 0x24 | K_TAN |
| N | 0x43 | 0x1C | K_LPAREN |
| M | 0x53 | 0x14 | K_RPAREN |
| Left Shift | 0x06 | 0x39 | K_SETTINGS (OPTN) |
| Escape | 0x16 | 0x31 | K_BACK |
| Left | 0x26 | 0x29 | K_LEFT |
| \\ | 0x36 | 0x21 | K_OK |
| Right | 0x46 | 0x19 | K_RIGHT |
| PageDown | 0x56 | 0x11 | K_PGDOWN |
| Q | 0x05 | 0x3A | K_SHIFT |
| W | 0x15 | 0x32 | K_VAR |
| E | 0x25 | 0x2A | K_FUNC |
| O | 0x45 | 0x1A | K_CATALOG |
| P | 0x55 | 0x12 | K_TOOLS |
| Down | 0x35 | 0x22 | K_DOWN |
| Up | 0x37 | 0x20 | K_UP |
| PageUp | 0x57 | 0x10 | K_PGUP |
| Home | 0x17 | 0x30 | K_HOME — keytest exits ("Bye") |

`Up` and `PageUp` were captured in a second keytest session because `Home`
exits the program (the contact-sheet tile for those two keys shows the stale
"Bye" screen). Their live screenshots are `Up-live-z.png` / `PageUp-live-z.png`.

## Requested A–F mapping

The user-facing A–F labels refer to the **semantic** keys, which on the fx-92B
are physically labelled differently:

| Label | Physical host key | App code | Constant |
|---|---|---|---|
| A = x | A | 0x3B | K_X |
| B = frac | S | 0x33 | K_FRAC |
| C = sqrt | D | 0x2B | K_SQRT |
| D = x^t | J | 0x23 | K_POWER |
| E = x² | K | 0x1B | K_SQUARED |
| F = ; | L | 0x13 | K_LOGAB |

## Matrix-hold verification

Holding the raw matrix line with `casioctl key matrix <ki> <ko> press` shows
`key()` returning the code continuously, and `key_down(code)` returning 1.
Verified pairs (matrix → app code): `(6,4)`→0x19 Right, `(6,2)`→0x29 Left,
`(7,3)`→0x20 Up, `(5,3)`→0x22 Down.

`casioctl key press <name>` is a momentary pulse in this control channel;
`key hold <name> <ms>` presses and schedules a release. Neither emulates a
real sustained hold, so hold-repeat testing uses `key matrix … press`.

## Build

```
wizc --target 880 -o keytest_92b_dev.bin keytest_92b_dev.cwiz
```
