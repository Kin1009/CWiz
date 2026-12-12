# Algorithm — fx-580VN X CWiz app (mode D / slot 13)

A standalone reimplementation of the fx-92 / CY-23D **Algorithm** app as a
`#cwapp 13 "Algorithm"` firmware-patch app.  Raw donor blobs were not viable:
the donor algorithm mode is 44 `CMP …, #0EH` sites plus ~86 shared functions
woven through all four ROM banks (see
`firmware-re/fx580/algo_port/docs/donor-analysis.md`).  This project implements
the observable behaviour instead, using the already-solved CWiz mode-D ABI.

All sources are UTF-8 without BOM and use plain, readable identifiers and
string literals.

## Files

| File | Role |
|---|---|
| `main.cwiz` | App entry, state machine, key handling |
| `algo_mem.cwiz` | Reserved-RAM windows, byte access, headless state markers |
| `algo_program.cwiz` | Compact token store (insert/edit/delete lines) |
| `algo_turtle.cwiz` | Turtle runtime (Move / Turn / Direction / Go to x,y) |
| `algo_ui.cwiz` | Prompt, editor, argument, run screens and status masking |
| `docs/design.md` | Behaviour, memory layout, verification notes |
| `tools/make_model.py` | Stock model + built ROM -> `build/model` |
| `tools/drive_algoapp.py` | Headless casioctl pretest driver |
| `Makefile` | `build`, `model`, `pretest`, `run`, `clean` |

## Build / test

```
cd /Volumes/Code/Wiz/algorithm_app
make build       # -> build/algorithm.bin (wizc --cwapp, slot 13, key D)
make model       # -> build/model (stock fx-580VN X model + built ROM)
make pretest     # headless launch/edit/run evidence in build/evidence/
make run         # open CasioEmuMsvc on build/model
```

The compiler's "one 48x23 icon per mode" warning is expected; no icon is
shipped and the menu draws its own selection highlight.

## Keys

| Screen | Key | Action |
|---|---|---|
| Prompt | OPTN | Open the editor |
| Prompt | EXE | Run the current program |
| Editor | Up / Down | Move the cursor (5-row scrolling window) |
| Editor | 1 / 2 / 3 / 4 | Insert Move / Turn / Direction / Go to x,y at the cursor (or edit the selected line) |
| Editor | EXE | Run the program |
| Editor | DEL | Delete the selected line |
| Editor | AC | Clear the program |
| Editor | OPTN / Left | Back to the prompt |
| Argument | digits | Enter the value |
| Argument | (-) | Toggle the sign of the current value |
| Argument | EXE | Advance to y (Go to) or commit the line |
| Argument | DEL / AC | Backspace / cancel |
| Run result | OPTN / other key | Back to editor; AC goes to the prompt |

MENU is handled by the CWiz runtime and returns to the calculator's mode menu.

## Turtle semantics

The 192x63 LCD is a turtle canvas starting at `(96, 31)` with heading 0.
Headings use **turn units**: 16 units per revolution, 0 = right (+x), increasing
clockwise (screen y grows downwards).

* `Move n` — draw `n` pixels along the current heading.
* `Turn n` — add `n` turn units to the heading (so `Turn 4` is a right angle).
* `Direction n` — set the absolute heading to `n` turn units.
* `Go to x,y` — draw a line from the current position to `(x, y)`.

Coordinates outside the screen are clipped and flagged (`CLIP` on the run
screen, `ST_ERROR` marker).  Heading vectors are integer approximations of
`cos/sin × 16`, so diagonal steps are within one pixel of the ideal line.

## Program storage

The firmware's reserved algorithm window `0xD600..0xD6FF` is excluded from the
CWiz allocator with `#avoidmem`.  Byte 0 of `0xD600` holds the line count; each
line occupies 5 bytes `[cmd, arg1lo, arg1hi, arg2lo, arg2hi]` (20 lines max).
A printed `Go to 40,20` line is 12 characters, so the compact form is shorter
than the displayed text.  `0xD670..0xD6FF` holds headless-readable state
markers (view, cursor, turtle x/y/heading, steps, error flags).

## Limitations

* Only the four donor commands are implemented.  The donor's Repeat, If,
  Ask/Assign, Wait, Pen Down and Show Result commands are not.
* Numeric arguments are signed 16-bit integers in hundredths-free whole units;
  there is no floating point, variable store or expression parser.
* There is no insert-in-middle reordering other than insert-at-cursor; editing
  a selected line replaces it in place.
* `Turn`/`Direction` are in 22.5-degree units, not degrees (documented above).
* No icon is supplied; the mode menu uses the stock blank icon.
* Not tested on real hardware — evidence is from CasioEmuMsvc only.
