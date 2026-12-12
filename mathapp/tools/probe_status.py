#!/usr/bin/env python3
"""Hold each modifier key inside slot 13 and capture the LCD status row.

Companion to drive_mathapp.py: it proves the app's mask_status() keeps the
SHIFT / ALPHA / M / VAR_STO status icons dark while the physical keys stay
held, by recording both a screenshot and the raw SB2 / LCD status bytes.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
TOOLS = Path("/Volumes/Code/Wiz/firmware-re/fx580/tools")
sys.path.insert(0, str(TOOLS))

import emulator_regression as er  # noqa: E402

WORK = Path("/Users/kin/Desktop/Wiz/temp/rawscan")
KEY = {
    "MENU": (7, 4), "SIN": (4, 3), "AC": (2, 4),
    "SHIFT": (7, 0), "ALPHA": (7, 1), "STO": (3, 0),
}
SB2 = 0xDDD3
LCD_STATUS = 0xF800


def press(ctl, name: str, hold: float = 0.08) -> None:
    ki, ko = KEY[name]
    ctl.text("key", "matrix", str(ki), str(ko), "press")
    time.sleep(hold)
    ctl.text("key", "matrix", str(ki), str(ko), "release")
    ctl.text("key", "releaseall")
    time.sleep(0.22)


def read_bytes(ctl, addr: int, n: int) -> list[int]:
    text = ctl.text("read", hex(addr), str(n))
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    fields = lines[-1].split("|")[0].split()
    try:
        return [int(x, 16) for x in fields[1:1 + n]]
    except (ValueError, IndexError):
        return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", type=Path, required=True)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    out = (args.out or HERE / "build" / "evidence").resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = WORK.resolve()
    work.mkdir(parents=True, exist_ok=True)

    app = er.first_existing(er.APP_CANDIDATES, "file")
    ctl_path = er.first_existing(er.CTL_CANDIDATES, "file")
    if not (app and ctl_path):
        raise SystemExit(json.dumps({"ok": False, "error": "no app/ctl"}))

    report: dict = {
        "rom": str(args.rom.resolve()),
        "rom_sha256": er.sha256_file(args.rom),
        "model": str(args.model.resolve()),
        "samples": [],
    }
    try:
        with er.Emulator(app, ctl_path, work, "status-probe",
                         args.model.resolve(), timeout=20.0) as emu:
            ctl = emu.ctl
            ctl.text("reset")
            ctl.text("resume")
            time.sleep(1.5)
            ctl.text("key", "releaseall")
            launched = False
            for attempt in range(10):
                press(ctl, "MENU")
                time.sleep(0.8)
                press(ctl, "SIN")
                time.sleep(0.9)
                pc = ctl.js("status")["pc"]
                if 0x30E40 <= pc < 0x40000:
                    launched = True
                    break
            report["launched"] = launched
            if launched:
                press(ctl, "AC")  # absorb the shortcut-key startup guard
                time.sleep(0.3)
                for name in ("SHIFT", "ALPHA", "STO"):
                    ki, ko = KEY[name]
                    ctl.text("key", "matrix", str(ki), str(ko), "press")
                    time.sleep(0.6)
                    sb2 = read_bytes(ctl, SB2, 23)
                    lcd = read_bytes(ctl, LCD_STATUS, 23)
                    shot = emu.screenshot(f"hold_{name}")
                    dest = out / f"status_hold_{name}.png"
                    if shot.get("ok") and Path(shot["path"]).is_file():
                        shutil.copy2(shot["path"], dest)
                        shot["path"] = str(dest)
                    report["samples"].append({
                        "key": name,
                        "sb2_status": " ".join(f"{b:02x}" for b in sb2),
                        "lcd_status": " ".join(f"{b:02x}" for b in lcd),
                        "modifier_bytes": {
                            "SHIFT": sb2[0] if sb2 else -1,
                            "ALPHA": sb2[1] if len(sb2) > 1 else -1,
                            "M": sb2[2] if len(sb2) > 2 else -1,
                            "VAR_STO": sb2[3] if len(sb2) > 3 else -1,
                        },
                        "screenshot": shot,
                    })
                    ctl.text("key", "releaseall")
                    time.sleep(0.3)
            ctl.text("pause")
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"[-800:]

    report["ok"] = (report.get("launched") is True and
                    len(report["samples"]) == 3 and "error" not in report and
                    all(s["screenshot"].get("ok") for s in report["samples"]))
    (out / "status_probe.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
