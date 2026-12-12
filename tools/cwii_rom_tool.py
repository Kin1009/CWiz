#!/usr/bin/env python3
"""cwii_rom_tool.py - inspect Casio CWII (fx-92B / fx-880BTG-class) ROMs and
replace the "power-off"/shutdown screen.

Research basis (verified 2026-12-12):
  https://t.20142022.xyz/            -- CW2 Web Tools (index.html)
  https://t.20142022.xyz/main.js     -- exact algorithms / signatures / cw2kbd
                                        KBD Patcher "Optional Shutdown Image"
  /Volumes/Code/Wiz/firmware-re/fx580/tools/nxu16.py
                                        -- exact nX-U16/100 decoder

Design rule: no opaque ROM address constants. Every address is either
  * discovered at runtime from a published (cited) byte signature, or
  * an explicitly documented scratch destination published by the web tool,
    verified at runtime to be in erased (0xFF) flash before use.

Usage examples:
  python3 cwii_rom_tool.py identify 92b-original.bin
  python3 cwii_rom_tool.py scan     92b-original.bin --json scan.json
  python3 cwii_rom_tool.py disasm   92b-original.bin 2:6E00 --count 32
  python3 cwii_rom_tool.py patch    92b-original.bin -o 92b-poweroff.bin \
        --image art.png --descriptor 92b-poweroff.desc.json
  python3 cwii_rom_tool.py verify   92b-poweroff.bin --descriptor 92b-poweroff.desc.json \
        --render-back 92b-poweroff-render.png
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

SITE = "https://t.20142022.xyz/"
SITE_JS = "https://t.20142022.xyz/main.js"
DECODER_DIR = Path("/Volumes/Code/Wiz/firmware-re/fx580/tools")

# Image geometry published by main.js set3_js()/shutdown patch.
IMG_W, IMG_H = 192, 63
PLANE_BYTES = (IMG_W // 8) * IMG_H  # 24*63 = 1512 = 0x5EA

# Scratch destinations published by main.js patchKbd(). Both are all-0xFF in
# the reference fx-92B ROM; verified again at patch time.
SITE_SHUTDOWN_FUNC = 0x5CBB0
SITE_SHUTDOWN_IMG = 0x5CC70
IMG_HDR = 0x10  # main.js: set3_js(bs + 0x10, bs + 0x10 + 0x5ea, ...)


# ---------------------------------------------------------------------------
# Signature database.  Patterns are byte strings with "??" wildcards, exactly
# as published in main.js (or a documented relaxed variant for a newer ROM
# firmware where three immediate operands changed).
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Sig:
    name: str
    pattern: str
    note: str
    relaxed: str | None = None          # verified alternative for fx-92B EY-007A
    source: str = SITE_JS


SIGNATURES: tuple[Sig, ...] = (
    Sig("spinit", "00 f0", "CWII/CWX reset vector (LE word 0xF000) at offset 0"),
    Sig("ki_mask_0xff", "ff 00 11 90 42 f0 1f fe", "cw2kbd keyboard mask"),
    Sig("ko_0_0x7f", "7f 00 11 90 46 f0 1f fe", "cw2kbd keyboard output"),
    Sig("delay", "ce f8 05 f2 91 a0 0a f0 35 c8", "delay() used by shutdown routine"),
    Sig("tick", "ce f8 01 ?? ?? ?? 05 f8 0b f0 00 03 3f fe 08 92 00 03 20 84 00 05 08 90 ff 02 00 01 04 e2",
        "tick(); immediate bytes differ on EY-007A",
        relaxed="ce f8 01 ?? ?? ?? 05 f8 0b f0 ?? ?? 3f fe 08 92 ?? ?? 20 84 00 05 08 90 ?? ?? 00 01 04 e2"),
    Sig("is_key_available", "1e 00 ff 10 fe c8 7f 00 11 90 46 f0 00 e0 10 92 40 f0 ff 72 00 60 1f fe",
        "key availability check"),
    Sig("ko_0", "00 02 11 92 46 f0 1f fe", "cw2kbd keyboard output (alt)"),
    Sig("ki_mask_0", "00 00 11 90 42 f0 1f fe", "cw2kbd keyboard mask (alt)"),
    Sig("exit", "ea a1 2e f4 3e f8 8e f2", "exit routine"),
    Sig("enter", "7e f8 6e f4 1a ae 1f fe", "function prologue helper; used to derive branch encodings"),
    Sig("sleep", "0c f0 14 f0 30 90 fd 20 31 90 0c f0 08 f0 50 00 a0 01 31 90 51 91 02 00 31 90 8f fe 8f fe 1f fe",
        "STOP/sleep routine; tail of shutdown routine"),
    Sig("animate", "ce f8 01 ?? ?? ?? 20 8a 05 fc 1c ce 01 ?? ?? ?? 0a d0 4e f0 08 b0 5e f0 06 d0 4e f0 04 b0 5e f0 03 d3 02 d2 01 d1 c0 90",
        "animation loop; +0x29 is a BL whose target is bit_blit"),
    Sig("exicon_func", "03 00 11 90 18 f0 1f fe", "optional exicon setup patch"),
    Sig("loading_icon", "a0 08 fa 09 aa 02 fa 03 17 00 00 8c 02 00 02 04 02 70",
        "optional loading-icon patch; absent on EY-007A"),
    Sig("language_lut", "5e f8 5e f4 05 f8 10 90 bb 91 00 01 06 f0 85 f2 2b 93 2a 92 08 a0 ?? ?? 26 f0 08 a2 fc ff 08 90 fe ff 25 f4 00 82 45 f0 1e f4 1e f8 1f fe",
        "language LUT locator (main.js lookupLanguage)"),
    Sig("menu", "00 82 e9 90 9f ff 00 03 25 f0 06 e2 01", "menu table locator (main.js getMenus)"),
    Sig("font_ne_00", "00 ?? 01 ?? 02 f2 b0 f4 d2 7c 78 02 c9", "CWII NE_00 font locator"),
    Sig("font_ne_fx", "00 01 0f 20 00 21 2b 91 2a 90 08 a2 ?? ?? 08 90 ?? ?? f2 b2 f4 d0", "CWII NE_Fx font locator"),
    Sig("memcpy_far", "5e fe 1a ae 6e f8 6e f4 5e fc 05 f8 20 8a 05 f4 20 86 42 b0 05 fc 0a ce 45 f0 c0 93 6f 90 41 93 81 e0 05 f4 81 ec 44 b0 ff e0 c4 b0 00 e0 44 b2 27 f0 f2 c1 85 f0 a0 82 1e fc 2e f4 2e f8 ea a1 1e fe",
        "optional; absent on EY-007A"),
    Sig("mul", "6e f4 5e f8 00 e8 00 86 24 f6 00 84 34 f4 41 87 56 88 10 84 24 f4 41 87 56 88 00 69 10 82 34 f2 86 f2 65 f0 1e f8 2e f4 1f fe",
        "multiply helper; used to derive cursor_render"),
    Sig("get_kiko_emu", "ce f8 {enter_bl} fe e1 f4 04 01 05 07 ce",
        "derived from BL(enter); +0x38/+0x44 hold BL targets scan_key/key_debounce"),
    Sig("render_copy", "ce f8 {enter_bl} fa e1 00 88 00 00 11 90 fc 91 10 90 08 92",
        "LCD copy; absent on EY-007A (call omitted in generated shutdown routine)"),
    Sig("emu_scan_key_1", "e5 f0 fa 10 fc 61 {tick_bl} a0 00 0f 01 {delay_bl}",
        "keyboard scan patch point; absent on EY-007A"),
    Sig("wait_key", "e5 f0 ca e0 {emu_scan_key_bl} e8 90 cb ff",
        "wait_key(); absent on EY-007A"),
)


# ---------------------------------------------------------------------------
# byte/signature helpers
# ---------------------------------------------------------------------------
def parse_sig(text: str) -> list[int | None]:
    return [None if p.lower() == "??" else int(p, 16) for p in text.split()]


_SIG_CACHE: dict[tuple, re.Pattern[bytes]] = {}


def sig_regex(pat: list[int | None]) -> re.Pattern[bytes]:
    key = tuple(pat)
    rx = _SIG_CACHE.get(key)
    if rx is None:
        # re.escape is essential: literal bytes such as 0x5E ('^'), 0x2E ('.')
        # and 0x7C ('|') are regex metacharacters.
        body = b"".join(b"." if p is None else re.escape(bytes((p,))) for p in pat)
        rx = re.compile(body, re.DOTALL)
        _SIG_CACHE[key] = rx
    return rx


def find_sig(rom: bytes | bytearray, pattern: str | list[int | None], start: int = 0) -> int:
    pat = parse_sig(pattern) if isinstance(pattern, str) else pattern
    m = sig_regex(pat).search(rom, start)
    return m.start() if m else -1


def find_all(rom: bytes | bytearray, pattern: str, limit: int = 8) -> list[int]:
    out: list[int] = []
    pos = 0
    while len(out) < limit:
        hit = find_sig(rom, pattern, pos)
        if hit < 0:
            break
        out.append(hit)
        pos = hit + 1
    return out


def fmt_branch(addr: int, bl: bool) -> str:
    """main.js formatBL()/formatB(): 01/00 F<n> <lo> <mid>."""
    return f"{1 if bl else 0:02X} F{(addr >> 16) & 0xF:X} {addr & 0xFF:02X} {(addr >> 8) & 0xFF:02X}"


def branch_bytes(addr: int, bl: bool = True) -> bytes:
    return bytes(int(x, 16) for x in fmt_branch(addr, bl).split())


def extract_branch(rom: bytes | bytearray, off: int) -> int:
    """main.js extractBranch(): ((b1&0xF)<<16) | b2 | (b3<<8)."""
    return ((rom[off + 1] & 0xF) << 16) | rom[off + 2] | (rom[off + 3] << 8)


def u16le(rom: bytes | bytearray, off: int) -> int:
    return rom[off] | (rom[off + 1] << 8)


def is_erased(buf: bytes | bytearray, start: int, length: int) -> bool:
    return start >= 0 and start + length <= len(buf) and all(b == 0xFF for b in buf[start:start + length])


# ---------------------------------------------------------------------------
# ROM identification + checksum (site algorithm, no hardcoded version offset)
# ---------------------------------------------------------------------------
@dataclass
class RomInfo:
    path: str
    size: int
    sha256: str
    spinit: int
    kind: str
    version: str = ""
    version_addr: int = -1
    checksum_addr: int = -1
    desired_sum: int = -1
    computed_sum: int = -1
    checksum_ok: bool | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "path": self.path, "size": hex(self.size),
            "sha256": self.sha256, "spinit": hex(self.spinit),
            "kind": self.kind, "version": self.version,
            "version_addr": hex(self.version_addr) if self.version_addr >= 0 else None,
            "checksum_addr": hex(self.checksum_addr) if self.checksum_addr >= 0 else None,
            "desired_sum": hex(self.desired_sum) if self.desired_sum >= 0 else None,
            "computed_sum": hex(self.computed_sum) if self.computed_sum >= 0 else None,
            "checksum_ok": self.checksum_ok, "notes": self.notes,
        }


def compute_checksum(rom: bytes | bytearray, kind: str) -> int:
    """main.js calc_js() word-based LE subtraction, per ROM kind."""
    s = 0
    if kind == "CWX":
        ranges = ((0, 0xFC00), (0x10000, 0x2FFF6))
    elif kind == "CWII":
        ranges = ((0, 0xFC00), (0x10000, 0x5FFF6))
    else:
        raise ValueError(f"no checksum algorithm for {kind}")
    for start, end in ranges:
        for i in range(start, min(end, len(rom)) - 1, 2):
            s -= u16le(rom, i)
    return s & 0xFFFF


def detect_version(rom: bytes | bytearray, computed: int) -> tuple[str, int, int]:
    """Find the 8-byte ASCII version + following LE16 checksum word by
    structure, scanning the tail.  Avoids a hardcoded version offset."""
    # The site publishes 0x5ffee for CWII, but a 1 MB image (fx-92B) has extra
    # banks after 0x60000, so scan the whole image rather than only its tail.
    tail_start = 0
    found: list[tuple[int, str, int]] = []
    for off in range(tail_start, len(rom) - 10):
        b = rom[off:off + 8]
        if all(0x20 <= x <= 0x7E for x in b):
            want = u16le(rom, off + 8)
            if want == computed:
                found.append((off, b.decode("ascii"), want))
    if not found:
        # Fallback: printable 8-byte string nearest the end (still no fixed
        # offset; the site documents 0x5ffee for CWII but we don't hardcode it).
        for off in range(len(rom) - 10, tail_start, -1):
            b = rom[off:off + 8]
            if len(b) == 8 and all(0x20 <= x <= 0x7E for x in b):
                return b.decode("ascii"), off, u16le(rom, off + 8)
        return "", -1, -1
    # Several mirrored copies exist in the 1 MB image (0x5ffee, 0x71fee,
    # 0xf1fee).  Use the canonical lowest one published by the site.
    off, text, want = min(found, key=lambda t: t[0])
    return text, off, want


def identify(rom: bytes, path: str = "") -> RomInfo:
    spinit = u16le(rom, 0) if len(rom) >= 2 else -1
    size = len(rom)
    kind = "UNKNOWN"
    notes: list[str] = []
    if spinit == 0xF000:
        if size == 0x40000:
            kind = "CWX"
        elif size > 0x40000:
            kind = "CWII"
            if size < 0x60000:
                notes.append("CWII ROM shorter than 0x60000 (site minimum)")
        else:
            notes.append("spinit=0xF000 but size < 0x40000")
    elif spinit in (0x8DFE, 0x8E00):
        kind = "ES"
    elif spinit in (0x8DEC, 0x8DF2):
        kind = "ESP1"
    elif spinit == 0x8DEA:
        kind = "ESP2"

    info = RomInfo(
        path=path, size=size,
        sha256=hashlib.sha256(rom).hexdigest(),
        spinit=spinit, kind=kind, notes=notes,
    )
    if kind in ("CWX", "CWII"):
        try:
            computed = compute_checksum(rom, kind)
            version, vaddr, want = detect_version(rom, computed)
            info.computed_sum = computed
            info.version = version
            info.version_addr = vaddr
            info.checksum_addr = vaddr + 8 if vaddr >= 0 else -1
            info.desired_sum = want
            info.checksum_ok = (want == computed)
        except Exception as exc:  # pragma: no cover
            info.notes.append(f"checksum error: {exc}")
    return info


# ---------------------------------------------------------------------------
# scan
# ---------------------------------------------------------------------------
def resolved_signatures(rom: bytes | bytearray) -> list[tuple[Sig, str, bool]]:
    """Return (signature, concrete pattern, is_relaxed)."""
    enter = find_sig(rom, next(s.pattern for s in SIGNATURES if s.name == "enter"))
    delay = find_sig(rom, next(s.pattern for s in SIGNATURES if s.name == "delay"))
    tick_addr = -1
    tick_sig = next(s for s in SIGNATURES if s.name == "tick")
    if enter >= 0:
        tick_pat = tick_sig.pattern.replace("{enter_bl}", fmt_branch(enter, True))
        tick_addr = find_sig(rom, tick_pat)
        if tick_addr < 0 and tick_sig.relaxed:
            tick_addr = find_sig(rom, tick_sig.relaxed.replace("{enter_bl}", fmt_branch(enter, True)))
    emu1 = -1
    if tick_addr >= 0 and delay >= 0:
        emu1 = find_sig(rom,
                        f"e5 f0 fa 10 fc 61 {fmt_branch(tick_addr, True)} a0 00 0f 01 {fmt_branch(delay, True)}")
    out: list[tuple[Sig, str, bool]] = []
    for s in SIGNATURES:
        pat = s.pattern
        if "{enter_bl}" in pat:
            if enter < 0:
                continue
            pat = pat.replace("{enter_bl}", fmt_branch(enter, True))
        if "{tick_bl}" in pat:
            if emu1 < 0:
                continue
            pat = pat.replace("{tick_bl}", fmt_branch(extract_branch(rom, emu1 + 0x6), True))
        if "{emu_scan_key_bl}" in pat:
            if emu1 < 0:
                continue
            pat = pat.replace("{emu_scan_key_bl}", fmt_branch(emu1 - 0x114, True))
        if "{delay_bl}" in pat:
            if delay < 0:
                continue
            pat = pat.replace("{delay_bl}", fmt_branch(delay, True))
        out.append((s, pat, False))
        if s.relaxed:
            out.append((s, s.relaxed.replace("{enter_bl}", fmt_branch(enter, True) if enter >= 0 else "?? ?? ?? ??")
                        if "{enter_bl}" in s.relaxed else s.relaxed, True))
    return out


def scan(rom: bytes, limit: int = 5) -> dict:
    results: dict[str, object] = {}
    for sig, pat, relaxed in resolved_signatures(rom):
        hits = find_all(rom, pat, limit)
        key = sig.name + (" [relaxed]" if relaxed else "")
        results[key] = {
            "pattern": pat, "note": sig.note, "source": sig.source,
            "hits": [hex(h) for h in hits],
        }
    # derived branch targets that matter for the shutdown patch
    derived: dict[str, object] = {}
    enter = find_sig(rom, next(s.pattern for s in SIGNATURES if s.name == "enter"))
    anim = find_sig(rom, next(s.pattern for s in SIGNATURES if s.name == "animate"))
    if anim >= 0:
        # main.js uses extractBranch(animate+0x29).  On the fx-92B EY-007A
        # firmware the BL is at +0x28 instead (site pattern is 0x28 bytes
        # long); +0x29 yields 0xA087C, which is all-zero flash.  Scan a small
        # window for the real BL and validate that its target is real code.
        bl_at = -1
        for delta in (0x28, 0x29, 0x2A, 0x2B, 0x2C):
            p = anim + delta
            if p + 4 > len(rom) or rom[p] != 0x01 or (rom[p + 1] & 0xF0) != 0xF0:
                continue
            target = extract_branch(rom, p)
            if 0 < target < len(rom) - 4 and any(b not in (0x00, 0xFF) for b in rom[target:target + 8]):
                bl_at, bit_blit = p, target
                break
        if bl_at >= 0:
            derived["bit_blit"] = hex(bit_blit)
            derived["bit_blit_evidence"] = (f"BL @ animate@0x{anim:x}+0x{bl_at - anim:x} "
                                            f"-> extractBranch(0x{bl_at:x})")
            if bl_at != anim + 0x29:
                derived["bit_blit_note"] = ("site uses +0x29; fx-92B EY-007A has the BL at "
                                            f"+0x{bl_at - anim:x} (site offset is stale/off-by-one)")
        else:
            derived["bit_blit"] = hex(extract_branch(rom, anim + 0x29))
            derived["bit_blit_evidence"] = f"extractBranch(animate@0x{anim:x}+0x29) [site verbatim]"
    if enter >= 0:
        derived["enter_bl"] = fmt_branch(enter, True)
    for name in ("tick", "delay", "sleep", "ki_mask_0", "ko_0"):
        hits = find_all(rom, next(s.pattern for s in SIGNATURES if s.name == name), 1)
        if hits:
            derived[name] = hex(hits[0])
    derived["source"] = SITE_JS
    results["_derived"] = derived
    return results


# ---------------------------------------------------------------------------
# disassembly (exact nX-U16/100 decoder from the Wiz tree)
# ---------------------------------------------------------------------------
def load_decoder(override: str | None):
    directory = Path(override) if override else DECODER_DIR
    if not (directory / "nxu16.py").exists():
        raise SystemExit(f"decoder not found in {directory}; pass --decoder DIR")
    sys.path.insert(0, str(directory))
    try:
        from nxu16 import decode, format_exact  # type: ignore
    except ImportError as exc:
        raise SystemExit(f"cannot import nxu16 decoder: {exc}")
    return decode, format_exact


def parse_addr(spec: str) -> int:
    spec = spec.strip()
    if ":" in spec:
        bank, off = spec.split(":", 1)
        bank = bank.strip()
        bval = int(bank, 16) if not bank.lower().startswith("0x") else int(bank, 16)
        return (bval << 16) | int(off, 16)
    return int(spec, 0)


# ---------------------------------------------------------------------------
# image <-> two-plane CWII bitmap (main.js set3_js / composeMainMenuImage)
# ---------------------------------------------------------------------------
def encode_image(img, width: int = IMG_W, height: int = IMG_H) -> tuple[bytearray, bytearray]:
    """Return (plane1, plane2). Bit set = darker. Two grey bits per pixel."""
    from PIL import Image  # deferred so non-image commands work without PIL
    img = img.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
    px = img.load()
    p1 = bytearray(width // 8 * height)
    p2 = bytearray(width // 8 * height)
    for y in range(height):
        for x in range(width):
            r, g, b = px[x, y]
            grey = (r * 299 + g * 587 + b * 114) // 1000
            lvl = grey >> 6  # 0..3
            mask = 0x80 >> (x & 7)
            byte = (y * (width // 8)) + (x >> 3)
            if lvl & 1:
                p1[byte] &= ~mask
            else:
                p1[byte] |= mask
            if lvl & 2:
                p2[byte] &= ~mask
            else:
                p2[byte] |= mask
    return p1, p2


def decode_image(p1: bytes, p2: bytes, width: int = IMG_W, height: int = IMG_H):
    from PIL import Image
    img = Image.new("RGB", (width, height))
    px = img.load()
    for y in range(height):
        for x in range(width):
            byte = y * (width // 8) + (x >> 3)
            mask = 0x80 >> (x & 7)
            v = (2 if p2[byte] & mask else 0) + (1 if p1[byte] & mask else 0)
            grey = 255 - v * 85
            px[x, y] = (grey, grey, grey)
    return img


def render_text_image(text: str, width: int = IMG_W, height: int = IMG_H, font_path: str | None = None):
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    font = None
    if font_path:
        font = ImageFont.truetype(font_path, 14)
    else:
        for candidate in ("/System/Library/Fonts/Supplemental/Arial.ttf",
                          "/System/Library/Fonts/Helvetica.ttc"):
            if Path(candidate).exists():
                font = ImageFont.truetype(candidate, 14)
                break
        if font is None:
            font = ImageFont.load_default()
    lines: list[str] = []
    for raw in text.replace("\\n", "\n").split("\n"):
        while len(raw) > width // 8:
            lines.append(raw[:width // 8])
            raw = raw[width // 8:]
        lines.append(raw)
    y = 2
    for line in lines[: height // 15]:
        draw.text((2, y), line, fill="black", font=font)
        y += 15
    return img


# ---------------------------------------------------------------------------
# patch
# ---------------------------------------------------------------------------
@dataclass
class PatchResult:
    output: str
    descriptor: dict
    warnings: list[str]


def build_shutdown_routine(rom: bytes, bs: int, funcs: dict[str, int], with_render_copy: bool) -> bytes:
    """main.js patchKbd() shutdown_func_str, with render_copy optional."""
    zz, yy, xx = bs & 0xFF, (bs >> 8) & 0xFF, (bs >> 16) & 0xF
    # referenced fields through 3-byte absolute address of the descriptor
    parts = [
        "00 00 11 90 d1 f0 0c f0",
        f"{zz:02X} {yy:02X} {xx:02X}",
        f"E3 54 90 6E F0 {xx:02X}",
        f"E3 54 90 6E F0 {xx:02X}",
        f"E3 54 90",
        fmt_branch(funcs["bit_blit"], True),
    ]
    if with_render_copy:
        parts.append(fmt_branch(funcs["render_copy"], True))
    parts += [
        "a0 00 0f 01",
        fmt_branch(funcs["delay"], True),
        "03 00 11 90 31 f0 00 00 11 90 3d f0 11 90 0a f0 "
        "11 90 10 f0 11 90 11 f0 11 90 12 f0",
        fmt_branch(funcs["ki_mask_0"], True),
        fmt_branch(funcs["ko_0"], True),
        fmt_branch(funcs["sleep"], False),
    ]
    return bytes(int(x, 16) for token in parts for x in token.split())


def patch_rom(src: bytes, args) -> PatchResult:
    out_path = Path(args.output).resolve()
    in_path = Path(args.rom).resolve()
    if out_path == in_path:
        raise SystemExit("refusing to overwrite the input ROM; use a different -o path")
    if in_path.is_relative_to("/Applications"):  # extra safety on top of user instruction
        raise SystemExit("input ROM is under /Applications; copy it to a writable workspace first")

    info = identify(src, str(in_path))
    warnings: list[str] = []
    if info.kind != "CWII":
        warnings.append(f"ROM identified as {info.kind}, not CWII; patch may be invalid")

    buf = bytearray(src)
    scanres = scan(src)
    derived = scanres["_derived"]

    sig_pats = {s.name: pat for s, pat, _ in resolved_signatures(src)}
    funcs: dict[str, int] = {}
    for name in ("bit_blit", "delay", "sleep", "ki_mask_0", "ko_0", "render_copy"):
        if name in derived:
            funcs[name] = int(derived[name], 16)
        elif name in sig_pats:
            hits = find_all(src, sig_pats[name], 1)
            if hits:
                funcs[name] = hits[0]
    required = ("bit_blit", "delay", "sleep", "ki_mask_0", "ko_0")
    missing = [n for n in required if n not in funcs]
    if missing:
        raise SystemExit("cannot build shutdown routine; missing signatures: " + ", ".join(missing))
    with_rc = "render_copy" in funcs
    if not with_rc:
        warnings.append("render_copy signature absent on this firmware; generated routine omits "
                        "the render_copy call (bit_blit + delay only)")

    # image selection
    bs = int(args.image_addr, 0) if args.image_addr else SITE_SHUTDOWN_IMG
    func_addr = int(args.func_addr, 0) if args.func_addr else SITE_SHUTDOWN_FUNC
    total_img = IMG_HDR + PLANE_BYTES * 2
    if not is_erased(buf, bs, total_img):
        raise SystemExit(f"image region 0x{bs:x}..0x{bs+total_img:x} is not erased; choose --image-addr")

    routine = build_shutdown_routine(src, bs, funcs, with_rc)
    if not is_erased(buf, func_addr, len(routine)):
        raise SystemExit(f"routine region 0x{func_addr:x}..0x{func_addr+len(routine):x} is not erased; "
                         "choose --func-addr")

    if args.image:
        from PIL import Image
        img = Image.open(args.image)
    elif args.text is not None:
        img = render_text_image(args.text, font_path=args.font)
    else:
        raise SystemExit("provide --image PNG or --text STRING")
    p1, p2 = encode_image(img)

    buf[bs + IMG_HDR: bs + IMG_HDR + PLANE_BYTES] = p1
    buf[bs + IMG_HDR + PLANE_BYTES: bs + IMG_HDR + 2 * PLANE_BYTES] = p2
    struct.pack_into("<I", buf, bs, bs + IMG_HDR + PLANE_BYTES)   # plane2 (grey MSB)
    struct.pack_into("<I", buf, bs + 4, bs + IMG_HDR)            # plane1 (grey LSB)
    buf[bs + 8: bs + 12] = bytes([0, 0, IMG_W, IMG_H])           # site descriptor layout
    buf[func_addr: func_addr + len(routine)] = routine

    hook = None
    if args.hook_addr:
        hook = parse_addr(args.hook_addr)
        if hook + 4 > len(buf):
            raise SystemExit("hook address out of range")
        buf[hook: hook + 4] = branch_bytes(func_addr, True)
        warnings.append(f"hook at 0x{hook:x} overwritten with a 4-byte BL (site patches 18 bytes)")
    else:
        wk = None
        for sig, pat, _ in resolved_signatures(src):
            if sig.name == "wait_key":
                wk = find_sig(src, pat)
                break
        if wk is not None and wk >= 0:
            hook = wk + 0x9C
            buf[hook: hook + 4] = branch_bytes(func_addr, True)
        else:
            warnings.append("no wait_key signature on this firmware: shutdown image/descriptor/routine "
                            "were written but no activation hook was installed; pass --hook-addr "
                            "to wire it manually")

    # checksum repair (site algorithm).  Mask interrupts for CWII mirror.
    new_sum = compute_checksum(buf, info.kind)
    if info.checksum_addr >= 0:
        struct.pack_into("<H", buf, info.checksum_addr, new_sum)
        new_sum = compute_checksum(buf, info.kind)
    if info.kind == "CWII" and len(buf) >= 0x80000 and is_erased(buf, 0x70000, 0x2000):
        buf[0x70000:0x72000] = buf[0x5E000:0x60000]
        warnings.append("mirrored 0x5E000..0x60000 to 0x70000..0x72000 per main.js patchChecksum")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(buf)

    descriptor = {
        "schema": "cwii-poweroff-screen/1",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source_rom": str(in_path),
        "source_sha256": info.sha256,
        "output_rom": str(out_path),
        "output_sha256": hashlib.sha256(buf).hexdigest(),
        "rom_kind": info.kind,
        "version": info.version,
        "image": {"width": IMG_W, "height": IMG_H,
                  "encoding": "two 1-bit planes, MSB-first, bit set = darker, grey=(p2?2:0)+(p1?1:0)"},
        "descriptor_addr": hex(bs),
        "descriptor_bytes": buf[bs:bs + 12].hex(" "),
        "plane1_addr": hex(bs + IMG_HDR),
        "plane2_addr": hex(bs + IMG_HDR + PLANE_BYTES),
        "shutdown_func_addr": hex(func_addr),
        "shutdown_func_bytes": routine.hex(" "),
        "functions": {k: hex(v) for k, v in funcs.items()},
        "hook_addr": hex(hook) if hook is not None else None,
        "checksum": {"addr": hex(info.checksum_addr) if info.checksum_addr >= 0 else None,
                     "value": hex(new_sum),
                     "ok": info.checksum_addr >= 0 and u16le(buf, info.checksum_addr) == new_sum,
                     "note": "value is recomputed over patched bytes; it necessarily differs from the original desired sum"},
        "evidence_sources": [SITE, SITE_JS, str(DECODER_DIR / "nxu16.py")],
        "warnings": warnings,
    }
    return PatchResult(str(out_path), descriptor, warnings)


# ---------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------
def verify(rom: bytes, desc_path: str | None, render_back: str | None) -> dict:
    info = identify(rom)
    out: dict = {"identify": info.to_dict()}
    if desc_path:
        desc = json.loads(Path(desc_path).read_text())
        bs = int(desc["descriptor_addr"], 16)
        p1 = int(desc["plane1_addr"], 16)
        p2 = int(desc["plane2_addr"], 16)
        fa = int(desc["shutdown_func_addr"], 16)
        out["descriptor_bytes"] = rom[bs:bs + 12].hex(" ")
        out["descriptor_matches"] = rom[bs:bs + 12].hex(" ") == desc["descriptor_bytes"]
        out["routine_matches"] = (rom[fa:fa + len(bytes.fromhex(desc["shutdown_func_bytes"]))].hex(" ")
                                  == desc["shutdown_func_bytes"])
        if render_back:
            decode_image(rom[p1:p1 + PLANE_BYTES], rom[p2:p2 + PLANE_BYTES]).save(render_back)
            out["rendered"] = render_back
    if info.checksum_addr >= 0:
        out["checksum_ok"] = u16le(rom, info.checksum_addr) == compute_checksum(rom, info.kind)
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("identify", help="detect ROM family, version and checksum")
    p.add_argument("rom")

    p = sub.add_parser("scan", help="signature / structural scan (site patterns)")
    p.add_argument("rom")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--json", help="write JSON report")

    p = sub.add_parser("disasm", help="linear nX-U16/100 disassembly")
    p.add_argument("rom")
    p.add_argument("start", help="linear hex or bank:offset (e.g. 2:6E00)")
    p.add_argument("--count", type=int, default=32, help="number of instructions")
    p.add_argument("--decoder", help="directory containing nxu16.py (default: Wiz tools dir)")

    p = sub.add_parser("patch", help="write a custom power-off image into a copied ROM")
    p.add_argument("rom")
    p.add_argument("-o", "--output", required=True)
    p.add_argument("--image", help="PNG, resized to 192x63")
    p.add_argument("--text", help="text to render as the power-off screen")
    p.add_argument("--font", help="optional TTF for --text")
    p.add_argument("--image-addr", help="override site image scratch address (hex)")
    p.add_argument("--func-addr", help="override site routine scratch address (hex)")
    p.add_argument("--hook-addr", help="BL to shutdown routine at this address (hex)")
    p.add_argument("--descriptor", help="write JSON descriptor sidecar")

    p = sub.add_parser("verify", help="verify patched ROM + optionally render image back to PNG")
    p.add_argument("rom")
    p.add_argument("--descriptor")
    p.add_argument("--render-back")

    args = ap.parse_args(argv)
    path = getattr(args, "rom", None)
    rom = Path(path).read_bytes() if path else b""

    if args.cmd == "identify":
        print(json.dumps(identify(rom, path).to_dict(), indent=2))
    elif args.cmd == "scan":
        rep = scan(rom, args.limit)
        print(json.dumps(rep, indent=2))
        if args.json:
            Path(args.json).write_text(json.dumps(rep, indent=2) + "\n")
    elif args.cmd == "disasm":
        decode, fmt = load_decoder(getattr(args, "decoder", None))
        start = parse_addr(args.start)
        for i, ins in enumerate(linear_range(decode, rom, start, args.count)):
            print(fmt(ins))
        return 0
    elif args.cmd == "patch":
        result = patch_rom(rom, args)
        if args.descriptor:
            Path(args.descriptor).write_text(json.dumps(result.descriptor, indent=2) + "\n")
        print(json.dumps({"output": result.output, "descriptor": args.descriptor,
                          "warnings": result.warnings}, indent=2))
    elif args.cmd == "verify":
        print(json.dumps(verify(rom, args.descriptor, args.render_back), indent=2))
    return 0


def linear_range(decode, rom: bytes, start: int, count: int):
    """Yield `count` decoded instructions from a linear 24-bit address."""
    addr = start
    for _ in range(count):
        ins = decode(rom, addr)
        yield ins
        nxt = ins.next_addr
        if nxt <= addr:
            break
        addr = nxt


if __name__ == "__main__":
    raise SystemExit(main())
