#!/bin/bash
# Build an fx-92B Secondaire ROM that lets a flat #for 880 Wiz/CWiz program
# return to the calculator's NATIVE menu instead of halting in __wiz_halt.
#
# A flat CWII program replaces the whole ROM, so there is no firmware to return
# to. This script keeps the stock firmware (and its menu) and installs the
# program as an extra cwmode mode:
#   1. cwmode --model 880 adds mode E1 whose entry is the program's $$start_up
#      at 0x00A8 (the flat image's reset-vector target).
#   2. The flat image is overlaid at 0x0006 (the stock 6-byte reset vector is
#      preserved), so all of its absolute code addresses remain valid.
#   3. __wiz_halt's self-branch is patched to B 0x34AF2, the instruction after
#      the generated main dispatcher's BL entry, so returning from main()
#      resumes the firmware loop and repaints the native mode menu.
#   4. The firmware mode-count byte at 0x1F34 is restored to 8; a large program
#      (hex editor) would otherwise overwrite it.
#
# Usage: build_hybrid_92b.sh <name> [program.bin]
#   e.g. build_hybrid_92b.sh keytest_92b_dev
#        build_hybrid_92b.sh hex_editor_92b_dev
#
# Outputs <name>.hybrid.bin next to this script. No ROM under /Applications is
# modified. Verified live with CasioEmuMsvc, see docs/DEV92B_EXIT_TO_MENU.md.
set -euo pipefail

NAME=${1:?usage: build_hybrid_92b.sh <name> [program.bin]}
DIR=$(cd "$(dirname "$0")" && pwd)
WIZ=${WIZ_ROOT:-/Volumes/Code/Wiz}
WIZC="$WIZ/build/wizc"
CWMODE="$WIZ/build/cwmode"
WORK=${WORK_DIR:-/Volumes/System (USB)/tmp/dev92b/exit_work}
STOCK="$WORK/92b-stock.bin"
ICON="$WORK/icon64.png"
TEXT0="$WORK/text0.png"
TEXT1="$WORK/text1.png"

mkdir -p "$WORK"
if [ ! -f "$STOCK" ]; then
    cp "/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/rom.bin" "$STOCK"
fi
# Generated images for the extra mode (64x16 icon, two 64x13 text bitmaps).
# The name bitmap is composed from the stock ROM's own label glyphs, so the
# added app reads like the built-in Calculate / Statistics / ... entries.
python3 - "$WORK" <<'PY'
import sys
from pathlib import Path
from PIL import Image, ImageDraw
w=Path(sys.argv[1]); ic=Image.new('RGB',(64,16),'white')
ImageDraw.Draw(ic).rectangle((1,1,62,14),outline='black'); ic.save(w/'icon64.png')
PY
python3 "$DIR/make_mode_label.py" "$STOCK" "$WORK/text_label.png" 'hexEdit'
cp "$WORK/text_label.png" "$WORK/text0.png"
cp "$WORK/text_label.png" "$WORK/text1.png"

BIN=${2:-"$DIR/$NAME.bin"}
if [ ! -f "$BIN" ]; then
    "$WIZC" --target 880 -o "$DIR/$NAME.bin" "$DIR/$NAME.cwiz"
    BIN="$DIR/$NAME.bin"
fi

# 1. cwmode must run BEFORE the overlay: the flat image's first bytes mimic the
#    "main entry" signature and would make signature discovery fail.
PRE="$WORK/$NAME.cwmode-pre.bin"
"$CWMODE" --model 880 "$STOCK" "$PRE" --modes 1 --code E1 \
    --icon "$ICON" --name "$TEXT0" --name "$TEXT1" --entry 0xA8

# 2-4. Overlay, halt patch, mode-count restore.
python3 - "$PRE" "$BIN" "$DIR/$NAME.hybrid.bin" <<'PY'
import sys
from pathlib import Path
pre=bytearray(Path(sys.argv[1]).read_bytes())
prog=Path(sys.argv[2]).read_bytes()
halt=None
for a in range(0,len(prog)-4,2):
    if prog[a]==0 and prog[a+1]==0xF0 and (prog[a+2]|(prog[a+3]<<8))==a:
        halt=a; break
if halt is None: raise SystemExit('__wiz_halt self-branch not found')
pre[0x6:0x6+len(prog)-6]=prog[6:]
pre[halt:halt+4]=bytes([0x00,0xF3,0xF2,0x4A])   # B 0x34AF2
pre[0x1F34]=0x08                                # firmware mode count
Path(sys.argv[3]).write_bytes(pre)
print(f'halt 0x{halt:X} -> B 0x34AF2; mode count restored at 0x1F34')
PY

shasum -a 256 "$DIR/$NAME.hybrid.bin"
