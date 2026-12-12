#!/usr/bin/env python3
"""Headless casioctl driver for the Math test cwapp.

Boots the built ROM in CasioEmuMsvc, launches slot 13 (shortcut D/SIN),
drives key sequences through the raw KI/KO matrix and captures screenshots
plus debugger-readable RAM evidence after every step.

A step is only marked passed when every declared check matches the RAM
evidence *and* its screenshot was captured successfully.  Failures are
recorded, never silently upgraded to a pass.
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

WORK = Path("/Users/kin/Desktop/Wiz/temp/mathapp-integration")

# Physical KI/KO from firmware-re/fx580/docs/rop-keymap.md
KEY = {
    "MENU": (7, 4), "SIN": (4, 3), "AC": (2, 4), "DEL": (2, 3),
    "EXE": (0, 6), "STO": (3, 0), "SHIFT": (7, 0), "ALPHA": (7, 1),
    "DOT": (3, 6), "ANS": (1, 6), "PLUS": (0, 3), "MINUS": (0, 4),
    "MUL": (1, 3), "DIV": (1, 4), "POWER": (5, 3), "SQRT": (5, 1),
    "SQUARED": (5, 2), "LOG": (5, 4), "LN": (5, 5), "INV": (4, 2),
    "COS": (4, 4), "TAN": (4, 5),
    "NEG": (4, 0), "DEG": (4, 1), "CALC": (6, 1),
    "SD": (3, 4), "MPLUS": (3, 5), "EXP10": (2, 6),
}
KEY.update({
    "0": (4, 6), "1": (0, 0), "2": (0, 1), "3": (0, 2),
    "4": (1, 0), "5": (1, 1), "6": (1, 2),
    "7": (2, 0), "8": (2, 1), "9": (2, 2),
})

ADDR_ANS = 0xD16C
ADDR_IN = 0xD180
ADDR_VARS = 0xD31A
ADDR_ALGO = 0xD600
VAR_A_SLOT = ADDR_VARS + 2 * 10  # 0xD32E


def press(ctl, name: str, hold: float = 0.08) -> None:
    ki, ko = KEY[name]
    ctl.text("key", "matrix", str(ki), str(ko), "press")
    time.sleep(hold)
    ctl.text("key", "matrix", str(ki), str(ko), "release")
    ctl.text("key", "releaseall")
    time.sleep(0.22)


def chord(ctl, modifier: str, name: str) -> None:
    ki, ko = KEY[modifier]
    ctl.text("key", "matrix", str(ki), str(ko), "press")
    time.sleep(0.06)
    press(ctl, name)
    ctl.text("key", "matrix", str(ki), str(ko), "release")
    ctl.text("key", "releaseall")
    time.sleep(0.24)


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


def word(ctl, addr: int) -> int:
    b = read_bytes(ctl, addr, 2)
    if len(b) < 2:
        return -1
    return b[0] | (b[1] << 8)


def make_check(name: str, expected, observed) -> dict:
    if isinstance(expected, tuple):  # inclusive (low, high) range
        ok = observed >= expected[0] and observed <= expected[1]
    else:
        ok = observed == expected
    return {"name": name, "expected": expected, "observed": observed, "pass": bool(ok)}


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
        "model_rom_sha256": er.sha256_file(args.model / "rom.bin"),
        "steps": [],
    }
    try:
        with er.Emulator(app, ctl_path, work, "mathapp-drive",
                         args.model.resolve(), timeout=20.0) as emu:
            ctl = emu.ctl
            report["hello"] = emu.hello
            ctl.text("reset")
            ctl.text("resume")
            time.sleep(1.5)
            ctl.text("key", "releaseall")
            emu.screenshot("00_boot")
            report["status_boot"] = ctl.js("status")

            # Slot 13 is launched by its D shortcut (physical SIN key) from
            # the mode menu.  Re-open the menu if the first shortcut press is
            # lost while the headless emulator is settling.
            launched = False
            for attempt in range(10):
                press(ctl, "MENU")
                time.sleep(0.8)
                if attempt == 0:
                    emu.screenshot("01_menu")
                press(ctl, "SIN")
                time.sleep(0.9)
                pc = ctl.js("status")["pc"]
                if 0x30E40 <= pc < 0x40000:
                    launched = True
                    report["launch_attempts"] = attempt + 1
                    break
            emu.screenshot("02_launch")
            report["status_launch"] = ctl.js("status")
            report["launched"] = launched
            # Absorb the app's startup guard with a harmless clear so the
            # first real expression key is never swallowed at launch.
            press(ctl, "AC")

            def step(label: str, keys, expected: dict) -> None:
                before_exe = word(ctl, ADDR_ALGO + 2)
                for key in keys:
                    if isinstance(key, tuple):
                        chord(ctl, key[0], key[1])
                    else:
                        press(ctl, key)
                time.sleep(0.25)
                ans = word(ctl, ADDR_ANS)
                var_a = word(ctl, VAR_A_SLOT)
                ui = read_bytes(ctl, ADDR_ALGO, 4)
                tokens = read_bytes(ctl, ADDR_IN, 10)
                exe_after = word(ctl, ADDR_ALGO + 2)
                shot = emu.screenshot(label)
                dest = out / f"{label}.png"
                if shot.get("ok") and Path(shot["path"]).is_file():
                    shutil.copy2(shot["path"], dest)
                    shot["path"] = str(dest)
                checks: list[dict] = []
                if "ans" in expected:
                    checks.append(make_check("ans", expected["ans"], ans))
                if "var_A" in expected:
                    checks.append(make_check("var_A", expected["var_A"], var_a))
                if "ui0" in expected:
                    checks.append(make_check("variables_view", expected["ui0"],
                                             ui[0] if ui else -1))
                if "exe_delta" in expected:
                    delta = exe_after - before_exe
                    checks.append(make_check("exe_evaluations", expected["exe_delta"],
                                             delta))
                checks.append({"name": "screenshot",
                               "expected": "captured",
                               "observed": shot.get("ok", False),
                               "pass": bool(shot.get("ok"))})
                passed = launched and all(c["pass"] for c in checks)
                report["steps"].append({
                    "label": label,
                    "keys": [k if isinstance(k, str) else list(k) for k in keys],
                    "ans_word": ans,
                    "var_A": var_a,
                    "ui_markers": ui,
                    "exe_count": exe_after,
                    "token_area": " ".join(f"{b:02x}" for b in tokens),
                    "screenshot": shot,
                    "checks": checks,
                    "pass": passed,
                })

            # 1. Simple addition.
            step("03_one_plus_two", ["1", "PLUS", "2", "EXE"],
                 {"ans": 300, "exe_delta": 1})
            press(ctl, "AC")

            # 2. Prefix square root.
            step("04_sqrt_nine", ["SQRT", "9", "EXE"],
                 {"ans": 300, "exe_delta": 1})
            press(ctl, "AC")

            # 3. Integer power, then EXE again: both presses must evaluate.
            step("05_power_two_cubed", ["2", "POWER", "3", "EXE", "EXE"],
                 {"ans": 800, "exe_delta": 2})
            press(ctl, "AC")

            # 4. STO A followed by EXE: the store goes through math_vars.
            step("06_sto_a", ["9", "STO", "NEG", "EXE"],
                 {"ans": 900, "var_A": 900, "exe_delta": 1})
            press(ctl, "AC")

            # 5. Change Ans, then recall ALPHA+A: proof that A, not the old
            #    answer, is read back.
            step("07_between_store", ["2", "PLUS", "2", "EXE"],
                 {"ans": 400, "var_A": 900})
            press(ctl, "AC")
            step("08_recall_a", [("ALPHA", "NEG"), "EXE"],
                 {"ans": 900, "var_A": 900, "exe_delta": 1})
            press(ctl, "AC")

            # 6. ALPHA+CALC emits a visible '=' which evaluation ignores.
            step("09_alpha_calc_equals", [("ALPHA", "CALC"), "7", "EXE"],
                 {"ans": 700, "exe_delta": 1})
            press(ctl, "AC")

            # 7. SHIFT+STO variable view; the UI marker must be set.
            step("10_shift_sto_view", ["1", "PLUS", "2", "EXE", ("SHIFT", "STO")],
                 {"ans": 300, "var_A": 900, "ui0": 1})
            # The first AC closes the view, the second clears the expression.
            press(ctl, "AC")
            press(ctl, "AC")

            # 8. SHIFT+sin is inverse sine in degrees.  math_tokens stores
            #    two fraction digits as hundredths, so 0.05 is ".", "0", "5".
            step("11_shift_sin_half", [("SHIFT", "SIN"), "DOT", "0", "5", "EXE"],
                 {"ans": (250, 330), "ui0": 0, "exe_delta": 1})
            press(ctl, "AC")

            # 9. A late pair of EXE presses still evaluates both times.
            step("12_late_exe", ["6", "MUL", "7", "EXE", "EXE"],
                 {"ans": 4200, "exe_delta": 2})

            report["status_final"] = ctl.js("status")
            ctl.text("pause")
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"[-800:]

    report["tests_passed"] = sum(1 for s in report["steps"] if s.get("pass"))
    report["tests_failed"] = sum(1 for s in report["steps"] if not s.get("pass"))
    report["ok"] = (report.get("launched") is True and
                    report["tests_failed"] == 0 and "error" not in report)
    (out / "drive_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "error": report.get("error"),
                      "launched": report.get("launched"),
                      "passed": report["tests_passed"],
                      "failed": report["tests_failed"],
                      "steps": [{"label": s["label"], "pass": s["pass"]}
                                for s in report["steps"]]}, indent=2))


if __name__ == "__main__":
    main()
