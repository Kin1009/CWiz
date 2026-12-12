#!/usr/bin/env python3
"""Headless casioctl driver for the Algorithm cwapp.

Boots the built ROM, launches slot 13 (shortcut D / physical SIN), captures the
prompt and editor, types three commands, runs them and captures the turtle.
A second program exercises Go to x,y and Direction.  Every step is checked
against RAM markers and a screenshot before it can pass.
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

WORK = Path("/Users/kin/Desktop/Wiz/temp/algorithm-app")

# Physical KI/KO from firmware-re/fx580/docs/rop-keymap.md and mathapp/docs/keys.md.
KEY = {
    "MENU": (7, 4), "SIN": (4, 3), "AC": (2, 4), "DEL": (2, 3),
    "EXE": (0, 6), "OPTN": (6, 0), "UP": (7, 2), "DOWN": (6, 3),
    "LEFT": (6, 2), "NEG": (4, 0),
}
KEY.update({
    "0": (4, 6), "1": (0, 0), "2": (0, 1), "3": (0, 2),
    "4": (1, 0), "5": (1, 1), "6": (1, 2),
    "7": (2, 0), "8": (2, 1), "9": (2, 2),
})

ADDR_PROG = 0xD600
ADDR_STATE = 0xD670
ST_VIEW = 0
ST_CURSOR = 1
ST_COUNT = 2
ST_LAST_CMD = 3
ST_XL, ST_XH, ST_YL, ST_YH = 4, 5, 6, 7
ST_HEADING = 8
ST_STEPS = 9
ST_ERROR = 10
ST_TOP = 14

VIEW_PROMPT, VIEW_EDITOR, VIEW_ARG, VIEW_RUN, VIEW_DONE = 0, 1, 2, 3, 4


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


def byte_at(ctl, addr: int) -> int:
    b = read_bytes(ctl, addr, 1)
    return b[0] if b else -1


def marker(ctl, off: int) -> int:
    return byte_at(ctl, ADDR_STATE + off)


def word_at(ctl, addr: int) -> int:
    b = read_bytes(ctl, addr, 2)
    if len(b) < 2:
        return -1
    return b[0] | (b[1] << 8)


def copy_raw_shot(emu, out: Path, label: str) -> dict:
    """Copy a screenshot taken outside snapshot() into the evidence folder."""
    shot = emu.screenshot(label)  # returns metadata for the existing raw file
    dest = out / f"{label}.png"
    if shot.get("ok") and Path(shot["path"]).is_file():
        shutil.copy2(shot["path"], dest)
        shot["path"] = str(dest)
    return shot


def make_check(name: str, expected, observed) -> dict:
    if isinstance(expected, tuple):
        ok = observed >= expected[0] and observed <= expected[1]
    else:
        ok = observed == expected
    return {"name": name, "expected": expected, "observed": observed, "pass": bool(ok)}


def snapshot(report, emu, ctl, out, label: str, keys, expected: dict) -> dict:
    for k in keys:
        press(ctl, k)
    time.sleep(0.25)
    prog = read_bytes(ctl, ADDR_PROG, 21)
    state = {
        "view": marker(ctl, ST_VIEW),
        "cursor": marker(ctl, ST_CURSOR),
        "count": marker(ctl, ST_COUNT),
        "last_cmd": marker(ctl, ST_LAST_CMD),
        "x": word_at(ctl, ADDR_STATE + ST_XL),
        "y": word_at(ctl, ADDR_STATE + ST_YL),
        "heading": marker(ctl, ST_HEADING),
        "steps": marker(ctl, ST_STEPS),
        "error": marker(ctl, ST_ERROR),
        "top": marker(ctl, ST_TOP),
    }
    shot = emu.screenshot(label)
    dest = out / f"{label}.png"
    if shot.get("ok") and Path(shot["path"]).is_file():
        shutil.copy2(shot["path"], dest)
        shot["path"] = str(dest)
    checks = [make_check(n, v, state.get(n, -1)) for n, v in expected.items()]
    checks.append({"name": "screenshot", "expected": "captured",
                   "observed": shot.get("ok", False), "pass": bool(shot.get("ok"))})
    step = {
        "label": label,
        "keys": list(keys),
        "state": state,
        "program_bytes": " ".join(f"{b:02x}" for b in prog),
        "screenshot": shot,
        "checks": checks,
        "pass": all(c["pass"] for c in checks),
    }
    report["steps"].append(step)
    return step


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
        "app": "algorithm_app",
        "rom": str(args.rom.resolve()),
        "rom_sha256": er.sha256_file(args.rom),
        "model": str(args.model.resolve()),
        "model_rom_sha256": er.sha256_file(args.model / "rom.bin"),
        "steps": [],
    }
    try:
        with er.Emulator(app, ctl_path, work, "algorithm-drive",
                         args.model.resolve(), timeout=20.0) as emu:
            ctl = emu.ctl
            report["hello"] = emu.hello
            ctl.text("reset")
            ctl.text("resume")
            time.sleep(1.5)
            ctl.text("key", "releaseall")
            report["shot_boot"] = copy_raw_shot(emu, out, "00_boot")
            report["status_boot"] = ctl.js("status")

            launched = False
            for attempt in range(10):
                press(ctl, "MENU")
                time.sleep(0.8)
                press(ctl, "SIN")
                time.sleep(0.9)
                pc = ctl.js("status")["pc"]
                if 0x30E40 <= pc < 0x40000:
                    launched = True
                    report["launch_attempts"] = attempt + 1
                    break
            report["launched"] = launched
            report["status_launch"] = ctl.js("status")
            report["shot_launch"] = copy_raw_shot(emu, out, "01_launch")

            # Absorb the launch key's still-held first event, as mathapp does.
            press(ctl, "AC")
            time.sleep(0.2)
            report["shot_prompt"] = copy_raw_shot(emu, out, "02_prompt")
            report["prompt_view"] = marker(ctl, ST_VIEW)
            report["prompt_ok"] = (report["prompt_view"] == VIEW_PROMPT)

            snapshot(report, emu, ctl, out, "03_editor", ["OPTN"],
                     {"view": VIEW_EDITOR, "count": 0})

            # Program 1: Move 10, Turn 4, Move 10.
            snapshot(report, emu, ctl, out, "04_move10",
                     ["1", "1", "0", "EXE"], {"view": VIEW_EDITOR, "count": 1})
            snapshot(report, emu, ctl, out, "05_turn4",
                     ["2", "4", "EXE"], {"view": VIEW_EDITOR, "count": 2})
            snapshot(report, emu, ctl, out, "06_move10_again",
                     ["1", "1", "0", "EXE"], {"view": VIEW_EDITOR, "count": 3})
            snap = snapshot(report, emu, ctl, out, "07_turtle_run", ["EXE"],
                            {"view": VIEW_DONE, "count": 3, "x": 106, "y": 41,
                             "heading": 4, "steps": 20, "error": 0, "last_cmd": 1})
            report["turtle_run_pass"] = snap["pass"]

            # Program 2: clear, then Go to 40,20 / Direction 8 / Move 10.
            press(ctl, "AC")            # done -> prompt
            press(ctl, "OPTN")          # prompt -> editor
            press(ctl, "AC")            # clear program
            time.sleep(0.2)
            snapshot(report, emu, ctl, out, "08_cleared", [],
                     {"view": VIEW_EDITOR, "count": 0})
            snapshot(report, emu, ctl, out, "09_goto",
                     ["4", "4", "0", "EXE", "2", "0", "EXE"],
                     {"view": VIEW_EDITOR, "count": 1})
            snapshot(report, emu, ctl, out, "10_direction",
                     ["3", "8", "EXE"], {"view": VIEW_EDITOR, "count": 2})
            snapshot(report, emu, ctl, out, "11_move_west",
                     ["1", "1", "0", "EXE"], {"view": VIEW_EDITOR, "count": 3})
            snap = snapshot(report, emu, ctl, out, "12_goto_run", ["EXE"],
                            {"view": VIEW_DONE, "count": 3, "x": 30, "y": 20,
                             "heading": 8, "error": 0, "last_cmd": 1})
            report["goto_run_pass"] = snap["pass"]

            # Delete one line from the editor and verify the count drops.
            press(ctl, "AC")            # done -> prompt
            press(ctl, "OPTN")          # prompt -> editor
            snapshot(report, emu, ctl, out, "13_deleted", ["UP", "DEL"],
                     {"view": VIEW_EDITOR, "count": 2})

            report["status_final"] = ctl.js("status")
            ctl.text("pause")
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"[-800:]

    report["tests_passed"] = sum(1 for s in report["steps"] if s.get("pass"))
    report["tests_failed"] = sum(1 for s in report["steps"] if not s.get("pass"))
    report["ok"] = (report.get("launched") is True and
                    report.get("prompt_ok") is True and
                    report.get("turtle_run_pass") is True and
                    report.get("goto_run_pass") is True and
                    report["tests_failed"] == 0 and "error" not in report)
    (out / "drive_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "error": report.get("error"),
                      "launched": report.get("launched"),
                      "prompt_ok": report.get("prompt_ok"),
                      "turtle_run_pass": report.get("turtle_run_pass"),
                      "goto_run_pass": report.get("goto_run_pass"),
                      "passed": report["tests_passed"],
                      "failed": report["tests_failed"],
                      "steps": [{"label": s["label"], "pass": s["pass"]}
                                for s in report["steps"]]}, indent=2))


if __name__ == "__main__":
    main()
