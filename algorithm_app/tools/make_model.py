#!/usr/bin/env python3
"""Assemble a CasioEmuMsvc model directory from stock model + built ROM.

Only the output directory is written; the stock model and the ROM are read.
This is a local copy of the pattern used by mathapp/tools/make_model.py.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", type=Path, required=True)
    ap.add_argument("--stock", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rom = args.rom.resolve()
    data = rom.read_bytes()
    if len(data) != 262144:
        raise SystemExit(f"ROM must be 262144 bytes, got {len(data)}")

    out = args.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in ("config.bin", "interface.png", "ram.dmp"):
        shutil.copy2(args.stock / name, out / name)
    shutil.copy2(rom, out / "rom.bin")
    print(f"model: {out} (rom {len(data)} bytes)")


if __name__ == "__main__":
    main()
