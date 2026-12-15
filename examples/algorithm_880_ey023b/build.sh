#!/bin/sh
# Reproducible build of the exact-style Algorithm cwapp for the NORMAL
# fx-880BTG (EY-023B).  Same 22-command app as algorithm_880plus_exactstyle,
# compiled for the CWII/nX-U8 target against the EY-023B ROM, with the real
# expression evaluator shim redirected to the EY-023B evaluator at 0x17E56.
set -e
W="$(cd "$(dirname "$0")" && pwd)"
R=/Volumes/Code/Wiz
S="/Volumes/System (USB)/tmp/algo880_ey023b"

mkdir -p "$W/build" "$S/rom"

python3 "$W/gen_strings.py"
WIZ_ROOT="$R" "$R/build/wizc" \
  --target cwapp_cwii \
  --rom "$S/rom/880-original.bin" \
  "$W/project.cwapplink" -o "$W/build/algorithm_cwapp.bin"
python3 "$W/finalize_rom.py"
echo "Final ROM: $W/build/algorithm_final.bin"
