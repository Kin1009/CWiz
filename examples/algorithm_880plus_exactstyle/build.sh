#!/bin/sh
# Reproducible build of the exact-style Algorithm cwapp for fx-880BTG PLUS.
set -e
W="$(cd "$(dirname "$0")" && pwd)"
R=/Volumes/Code/Wiz
S="/Volumes/System (USB)/tmp/algo880plus_exactstyle"

python3 "$W/gen_exactfont.py"
python3 "$W/gen_strings.py"
WIZ_ROOT="$R" "$R/build/wizc" \
  --target cwapp_880plus \
  --rom "$S/rom/880plus-original.bin" \
  "$W/project.cwapplink" -o "$W/build/algorithm_cwapp.bin"
python3 "$W/finalize_rom.py"
echo "Final ROM: $W/build/algorithm_final.bin"
