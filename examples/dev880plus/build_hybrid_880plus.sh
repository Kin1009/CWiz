#!/bin/bash
# Build a WORKING hybrid fx-880BTG PLUS (FY-523A) ROM that installs the flat
# #for 880 hex editor as a native menu mode and returns to the native menu on
# HOME (no "Bye"), like the fx-92B hybrid in ../dev92b/build_hybrid_92b.sh.
#
# The stock `cwmode --model 880` analyzer carries EY-007A (fx-92B) signatures
# and rejects FY-523A.  We therefore:
#   1. discover every FY-523A address from the ROM by signature and plant only
#      the bytes cwmode inspects (plant_fy523a.py);
#   2. run the unmodified stock `cwmode --model 880` with the approved 64x16
#      icon + 64x13 CW Text label and --entry 0xA8 (the flat image's reset
#      target / $$start_up);
#   3. restore every planted byte cwmode did not overwrite, overlay the flat
#      image at 0x6 (stock reset vector preserved), patch __wiz_halt to
#      B <main_hook + 4> == B 0x3D900 (firmware loop resume), and restore the
#      mode-count byte the overlay clobbers (finalize_hybrid_880plus.py).
#
# No ROM under /Applications is modified.  Verified live in CasioEmuMsvc; see
# /Volumes/System (USB)/tmp/DEV880PLUS_HYBRID.md.
#
# Usage: build_hybrid_880plus.sh [program.bin]
set -euo pipefail

DIR=$(cd "$(dirname "$0")" && pwd)
WIZ=${WIZ_ROOT:-/Volumes/Code/Wiz}
WIZC="$WIZ/build/wizc"
CWMODE="$WIZ/build/cwmode"
NAME=hex_editor_880plus
WORK=${WORK_DIR:-"/Volumes/System (USB)/tmp/dev880plus/hybrid"}
STOCK_SOURCE='/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-880BTG PLUS/rom.bin'
STOCK_EXPECT=708e40d7970cfd74743a1eaa5f7f3537143aed83d8693efa4e15db9fc67767d3
ICON=${ICON:-"$DIR/mode_icon.png"}          # approved 64x16 hex-grid icon
LABEL=${LABEL:-"$DIR/mode_label.png"}       # approved 64x13 CW Text label

mkdir -p "$WORK"
STOCK="$WORK/stock.bin"
cp "$STOCK_SOURCE" "$STOCK"
STOCK_HASH=$(shasum -a 256 "$STOCK" | awk '{print $1}')
[ "$STOCK_HASH" = "$STOCK_EXPECT" ] || { echo "unexpected stock ROM hash: $STOCK_HASH" >&2; exit 1; }
echo "stock ROM: $STOCK_HASH (unchanged)"

# Compile the flat image (or accept an explicit prebuilt one).
BIN=${1:-"$DIR/$NAME.bin"}
if [ ! -f "$BIN" ] || [ "$DIR/$NAME.cwiz" -nt "$BIN" ]; then
    "$WIZC" --target 880 -o "$DIR/$NAME.bin" "$DIR/$NAME.cwiz"
fi
BIN="$DIR/$NAME.bin"

# 1. Discover FY-523A signatures and plant cwmode's canonical patterns.
PLANTED="$WORK/planted.bin"
PLANT_JSON="$WORK/plant.json"
python3 "$DIR/plant_fy523a.py" "$STOCK" "$PLANTED" "$PLANT_JSON"

# 2. cwmode (unmodified) adds mode E1 with the approved icon + label.
PRE="$WORK/cwmode-pre.bin"
"$CWMODE" --model 880 "$PLANTED" "$PRE" --modes 1 --code E1 \
    --icon "$ICON" --name "$LABEL" --name "$LABEL" --entry 0xA8 --json

# 3. Restore planted bytes, overlay, halt patch, mode-count restore.
FINAL="$DIR/$NAME.hybrid.bin"
DESC="$DIR/$NAME.hybrid.json"
python3 "$DIR/finalize_hybrid_880plus.py" \
    "$STOCK" "$PLANTED" "$PRE" "$BIN" "$PLANT_JSON" "$FINAL" "$DESC"

echo "--- final ROM ---"
shasum -a 256 "$FINAL"
printf 'size  %s bytes\n' "$(stat -f %z "$FINAL")"
echo "descriptor: $DESC"
echo "stock re-check: $(shasum -a 256 "$STOCK_SOURCE" | awk '{print $1}')"
