# Algorithm mode on fx-880BTG PLUS (FY-523A)

Status (2026-12-13): a genuine, live-verified firmware **app/mode** named
`Algorithm` is installed on the fx-880BTG PLUS. It opens from the native mode
menu, shows the original fx-92B Algorithm icon byte-for-byte, offers the
`Move / Turn / Direction / Go to x,y` option list with numeric arguments, runs
the program on the turtle canvas, exits with HOME to the native menu, and
leaves built-in modes working.

**Important honesty note.** The running app's Wiz/CWiz source is a
behavioural reimplementation of the original Algorithm app (it follows the
original UI and key behaviour observed live on the fx-92B). The separate
instruction-by-instruction literal translation of the original handler was
produced as evidence (`examples/algorithm_880plus/build/literal_relocations.json`,
`literal_payload.bin`) but was **not** used as the final running app: it did not
execute correctly on FY-523A. No claim is made that the final app executes the
original 92B instruction stream.

## Paths

| Item | Path |
|---|---|
| Project | `/Volumes/Code/Wiz/examples/algorithm_880plus/` |
| Wiz sources | `algorithm_main_880plus.cwiz`, `algo_{mem,program,turtle,ui}_880plus.cwiz` |
| Icon | `algo_icon.png` (derived from the original 92B bitmap) |
| Builder | `project.cwapplink`, `finalize_rom.py`, `install_mode.cpp`, `build_patch.py` |
| Final ROM | `examples/algorithm_880plus/build/algorithm_final.bin` |
| Docs | `/Volumes/Code/Wiz/docs/ALGORITHM_880PLUS.md` |
| Evidence log | `/Volumes/System (USB)/tmp/algo880plus/REPORT.md` |
| Live screenshots | `/Volumes/System (USB)/tmp/algo880plus/live_cwapp/evidence/` |

## Hashes (SHA-256)

| File | SHA-256 |
|---|---|
| Stock FY-523A ROM (input) | `708e40d7970cfd74743a1eaa5f7f3537143aed83d8693efa4e15db9fc67767d3` |
| Stock fx-92B ROM (icon/UI source) | `3c5b26a5518326db72882d2f7cb9c394f33b3ee5b9a23b9aff71a33112b20e06` |
| `build/algorithm_cwapp.bin` (builder output) | see `build/final_report.json` |
| `build/algorithm_final.bin` (icon-fixed final) | `21e0f908d0633ea785a1fdd54456ee7d55f9f1eb70b06f40740cdc7c78f09b87` |
| Installed icon (0x100 @ `0x5C812`) | `18401b76273731b95d663a63c6b8aa0aea2442366919a7418e93ffc5de815f21` |
| Original icon (0x100 @ 92B `0x46974`) | `18401b76273731b95d663a63c6b8aa0aea2442366919a7418e93ffc5de815f21` |

Pixel diff: **0 differing bytes** over the full 64×16 two-plane icon.

## Build

```sh
cd /Volumes/Code/Wiz/examples/algorithm_880plus
/Volumes/Code/Wiz/build/wizc --target cwapp_880plus \
  --rom /Volumes/System\ \(USB\)/tmp/algo880plus/rom/880plus-original.bin \
  project.cwapplink -o build/algorithm_cwapp.bin
python3 finalize_rom.py          # installs the exact 92B icon bytes
```

The builder discovers all FY-523A addresses from ROM signatures
(mode count `0x230C`, mode table `0x655E`, string table `0x6938`, hooks
`0x49E92`/`0x4A10A`, main hook `0x3D8FC`, code end `0x5C812`). The source icon
is taken from the fx-92B mode descriptor table at `0x4C32`, Algorithm record
`0x4C62`: icon `0x46974`, label `0x485C6`.

## Live verification

Model: a private copy of the stock FY-523A model directory under
`/Volumes/System (USB)/tmp/algo880plus/live_cwapp/model`; `ram.dmp` removed
before launch. Headless emulator:
`/Volumes/Code/CasioEmuMsvc-Mod/build/CasioEmuMsvc/CasioEmuMsvc.app/Contents/MacOS/CasioEmuMsvc model=<dir> headless=1`.
Driver: `tools/drive_cwapp.py`.

Evidence (all under `live_cwapp/evidence/`):

* `v01_menu.png` / `v01_menu_zoom.png` — native menu, last page: `ALGORITHM`
  cell with the original icon (inverse video because selected).
* `v02_launched.png` — `ALGORITHM / Press [TOOLS] to create an algorithm. / TOOLS: edit`.
* `v03_editor.png` — editor with `1:<new>` and the `1-4 add EXE run DEL del` hint.
* `v04_arg.png` — `ENTER ARGUMENT / Move n: 0` (numeric entry screen).
* `v05_commit.png` — `1: Move 5` program line after typing `5` and confirming.
* `v10_turn90.png` — turtle canvas after running `Move 5` then `Turn 90`.
* `v07_home.png` — HOME returns to the native menu; PC `0x731C`, SP `0xECB2`
  (firmware stack), proving a clean exit.
* `v08_builtin.png` — a built-in mode (Equation) still opens after the app exits.

State markers (`0xC6D0`) prove the UI state machine rather than a static screen:
editor view `01`, argument view `02`, committed program count `01`, turtle
steps `05`, turtle x `0x65` after `Move 5`.
