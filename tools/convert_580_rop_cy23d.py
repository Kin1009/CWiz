#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""convert_580_rop_cy23d.py

Convert a Casio fx-580VN X ROP chain (4-byte words [lo, hi, bank, variant]) into
a CY-23D ROP chain, using only evidence-backed gadget mappings.

Sources of truth (never invent gadget addresses):
  * /Volumes/System (USB)/tmp/GADGET_CONVERSION_580_TO_CY23D.md
        -> authoritative table: 580 gadget address, 580/CY disassembly, CY address.
  * /Volumes/Code/Wiz/tools/rac-compiler/cy23d/gadgets.txt
        -> cross-check that a proposed CY address is a known CY-23D gadget.
  * disdrv on the 580 and CY-23D ROMs
        -> byte/semantic fingerprinting for code pointers that are NOT in the
           authoritative table.  Every such mapping records the exact fingerprint
           and the matched CY-23D address, so it is reproducible.

Only Python 3 stdlib is imported.  `disdrv` is invoked as an optional external
helper (subprocess) when disassembly evidence is wanted; without it, words are
classified from the authoritative table alone and unknown pointers are reported
as UNMAPPED instead of guessed.

Usage examples:
  python3 convert_580_rop_cy23d.py "/Volumes/System (USB)/tmp/580_docedit_font0e_input.txt" \
      --out-dir "/Volumes/System (USB)/tmp/docedit_cy23d" --verify
  python3 convert_580_rop_cy23d.py --chain-hex "a8 9f 00 00 34 7b 01 00" \
      --token-hex "fd 24 30 30" --base E9D4 --font-byte 0E
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import os
import re
import subprocess
import sys
from typing import Dict, List, Optional, Sequence, Tuple

# --------------------------------------------------------------------------- defaults

DEFAULT_REPORT = "/Volumes/System (USB)/tmp/GADGET_CONVERSION_580_TO_CY23D.md"
DEFAULT_CY_GADGETS = "/Volumes/Code/Wiz/tools/rac-compiler/cy23d/gadgets.txt"
DEFAULT_ROM_580 = "/Volumes/Code/Wiz/firmware-re/fx-580VN X.bin"
DEFAULT_ROM_CY = "/Volumes/Code/Wiz/CY-23D/rom.bin"
DEFAULT_DISDRV = "/Volumes/System (USB)/tmp/cwmac/disdrv"
DEFAULT_OUT_DIR = "/Volumes/System (USB)/tmp/docedit_cy23d"

DEFAULT_SOURCE_CHAIN_ADDR = 0xE9E0   # 580vnx/config.py overflow_initial_sp = 59872
DEFAULT_TARGET_BASE = 0xE9D4         # cy23d/config.json overflow_initial_sp = 59860
DEFAULT_TOKEN_ADDR = 0xD180
DEFAULT_FONT = 0x0E                  # "fixed font" build

RETURN_BYTES = (b"\x8e\xf2", b"\x1f\xfe", b"\x0f\xfe", b"\x8e\xf3")
BRANCH_MNEMONICS = {
    "BL", "B", "BEQ", "BNE", "BLT", "BLE", "BGT", "BGE", "BGTS", "BLS",
    "BRA", "BR", "BLX",
}

# --------------------------------------------------------------------------- helpers


def hx(value: int, width: int = 4) -> str:
    return "0x%0*X" % (width, value)


def parse_int(text: str) -> int:
    return int(text.strip().replace("0x", "").replace("0X", ""), 16)


def hexs(data: bytes) -> str:
    return " ".join("%02X" % b for b in data)


def normalize_disasm_lines(text: str) -> List[str]:
    """Normalise disdrv output lines so they can be compared reliably."""
    out = []
    for line in text.replace("<br>", "\n").splitlines():
        line = line.strip()
        if not line:
            continue
        # '0A33A: 31 90   ST      R0, [EA]'  ->  '0A33A 31 90 ST R0, [EA]'
        line = re.sub(r"\s+", " ", line)
        out.append(line)
    return out


def parse_disasm_bytes(text: str) -> Tuple[bytes, List[str], List[str]]:
    """Return (bytes, mnemonics, raw instruction strings) from a disdrv dump."""
    data = bytearray()
    mnems: List[str] = []
    instrs: List[str] = []
    for line in normalize_disasm_lines(text):
        m = re.match(r"^([0-9A-Fa-f]+):\s+((?:[0-9A-Fa-f]{2}\s+)*[0-9A-Fa-f]{2})\s+([A-Za-z][A-Za-z0-9_.]*)\b", line)
        if not m:
            continue
        raw = bytes(int(x, 16) for x in m.group(2).split())
        data.extend(raw)
        mnems.append(m.group(3).upper())
        instrs.append(line)
    return bytes(data), mnems, instrs


# --------------------------------------------------------------------------- input parsing


@dataclasses.dataclass
class ParsedInput:
    chain: bytes
    chain_addr: int
    token: bytes
    token_addr: int
    sections: Dict[str, str] = dataclasses.field(default_factory=dict)
    meta: Dict[str, str] = dataclasses.field(default_factory=dict)


def extract_hex_bytes(text: str) -> bytes:
    """Pull 2-digit hex byte tokens out of a section of the input file."""
    return bytes(int(x, 16) for x in re.findall(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{2}(?![0-9A-Fa-f])", text))


def parse_input_file(path: str) -> ParsedInput:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()

    # Section headers are bare 4-hex-digit addresses followed by ':' on their own line.
    marks = list(re.finditer(r"^\s*([0-9A-Fa-f]{4})\s*:\s*$", text, re.M))
    sections: Dict[str, str] = {}
    for idx, mark in enumerate(marks):
        end = marks[idx + 1].start() if idx + 1 < len(marks) else len(text)
        sections[mark.group(1).upper()] = text[mark.end():end]

    chain_addr = DEFAULT_SOURCE_CHAIN_ADDR
    if hex(DEFAULT_SOURCE_CHAIN_ADDR)[2:].upper().zfill(4) in sections:
        chain_hex = sections[hex(DEFAULT_SOURCE_CHAIN_ADDR)[2:].upper().zfill(4)]
    elif "E9E0" in sections:
        chain_hex = sections["E9E0"]
    elif sections:
        first = sorted(sections)[0]
        chain_addr = int(first, 16)
        chain_hex = sections[first]
    else:
        raise ValueError("input file has no '<ADDR> :' section")

    chain = extract_hex_bytes(chain_hex)
    if not chain:
        raise ValueError("no chain bytes found after the chain address section")

    # The token block: first D180 section that actually contains a run of hex bytes.
    token = b""
    token_addr = DEFAULT_TOKEN_ADDR
    for key in ("D180", sorted(sections)[0] if sections else ""):
        if key not in sections:
            continue
        block = sections[key]
        # prefer the first line in the block that is a pure hex-byte sequence
        for line in block.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if re.fullmatch(r"(?:\s*[0-9A-Fa-f]{2}\s*){6,}", stripped):
                token = extract_hex_bytes(stripped)
                token_addr = int(key, 16)
                break
        if token:
            break

    meta: Dict[str, str] = {}
    for label in ("Dạng ký tự", "Gán hex", "Token", "NOTE", "Hướng dẫn về phím"):
        pos = text.find(label + " :")
        if pos == -1:
            pos = text.find(label + ":")
        if pos != -1:
            tail = text[pos: pos + 700].splitlines()
            meta[label] = "\n".join(tail[:8])

    return ParsedInput(chain=chain, chain_addr=chain_addr, token=token,
                       token_addr=token_addr, sections=sections, meta=meta)


# --------------------------------------------------------------------------- authoritative table


@dataclasses.dataclass
class GadgetRow:
    name: str
    addr580: int
    addr_cy: Optional[int]
    bytes580: str
    disasm580: str
    semantics: str
    disasm_cy: str
    equivalence: str
    notes: str
    line_no: int
    source: str

    @property
    def confidence(self) -> str:
        e = self.equivalence.lower()
        if "medium" in e:
            return "medium"
        if "high" in e:
            return "high"
        return "unspecified"

    def evidence(self) -> str:
        return (
            "%s line %d: '%s' 580=%s -> CY=%s [%s] | 580 disasm: %s | CY disasm: %s | %s"
            % (os.path.basename(self.source), self.line_no, self.name,
               hx(self.addr580, 5), hx(self.addr_cy, 5) if self.addr_cy is not None else "-",
               self.equivalence, self.disasm580.replace("<br>", " / "),
               self.disasm_cy.replace("<br>", " / "), self.notes)
        )


def load_report_table(path: str) -> Dict[int, GadgetRow]:
    table: Dict[int, GadgetRow] = {}
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.lstrip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 9:
                continue
            m = re.fullmatch(r"0x([0-9A-Fa-f]{4,6})", cells[1])
            if not m:
                continue
            addr580 = int(m.group(1), 16)
            mcy = re.fullmatch(r"0x([0-9A-Fa-f]{4,6})", cells[5])
            addr_cy = int(mcy.group(1), 16) if mcy else None
            row = GadgetRow(
                name=cells[0], addr580=addr580, addr_cy=addr_cy,
                bytes580=cells[2], disasm580=cells[3], semantics=cells[4],
                disasm_cy=cells[6], equivalence=cells[7], notes=cells[8],
                line_no=lineno, source=path,
            )
            # First row wins; duplicates are alternate entry points of same body.
            table.setdefault(addr580, row)
    return table


def load_cy_gadget_set(path: str) -> Dict[int, str]:
    out: Dict[int, str] = {}
    if not os.path.isfile(path):
        return out
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("OMITTED"):
                continue
            parts = line.split(None, 1)
            if not re.fullmatch(r"[0-9A-Fa-f]{4,6}", parts[0]):
                continue
            out.setdefault(int(parts[0], 16), parts[1] if len(parts) > 1 else "")
    return out


# --------------------------------------------------------------------------- disassembly evidence


class Disassembler:
    def __init__(self, binary: str, rom580: str, romcy: str, enabled: bool = True):
        self.binary = binary
        self.rom580 = rom580
        self.romcy = romcy
        self.enabled = enabled and bool(binary) and os.path.isfile(binary)
        self.rom58_bytes = self._read(rom580)
        self.romcy_bytes = self._read(romcy)
        self._cache: Dict[Tuple[str, int, int], str] = {}

    @staticmethod
    def _read(path: str) -> Optional[bytes]:
        try:
            with open(path, "rb") as fh:
                return fh.read()
        except (OSError, ValueError):
            return None

    def run(self, rom: str, addr: int, count: int = 24) -> str:
        key = (rom, addr, count)
        if key in self._cache:
            return self._cache[key]
        if not self.enabled or not os.path.isfile(rom):
            return ""
        try:
            proc = subprocess.run([self.binary, rom, hx(addr, 5), str(count)],
                                  capture_output=True, text=True, timeout=20)
            out = proc.stdout if proc.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            out = ""
        self._cache[key] = out
        return out

    def _pattern(self, text: str, max_insn: int) -> Tuple[bytes, bytes, List[str], bytes]:
        """Build a byte pattern with wildcards over BL/branch operands."""
        pat = bytearray()
        mask = bytearray()
        mnems: List[str] = []
        consumed = 0
        # Re-parse into (raw bytes, mnemonic) pairs, keeping instruction boundaries.
        for line in normalize_disasm_lines(text):
            m = re.match(r"^[0-9A-Fa-f]+:\s+((?:[0-9A-Fa-f]{2}\s+)*[0-9A-Fa-f]{2})\s+([A-Za-z][A-Za-z0-9_.]*)\b", line)
            if not m:
                continue
            raw = bytes(int(x, 16) for x in m.group(1).split())
            mnem = m.group(2).upper()
            mnems.append(mnem)
            pat.extend(raw)
            if mnem in BRANCH_MNEMONICS:
                mask.extend(b"\x00" * len(raw))  # operand is relocated in CY
            else:
                mask.extend(b"\xff" * len(raw))
            consumed += 1
            if raw in RETURN_BYTES or consumed >= max_insn:
                break
        return bytes(pat), bytes(mask), mnems[:consumed], bytes(pat)


    def find_fingerprint(self, addr580: int, rom_cy: Optional[bytes] = None,
                         max_insn: int = 24) -> Dict:
        """Find byte-identical / relocated-BL equivalents of a 580 code pointer."""
        result = {"hits": [], "pattern": "", "mask": "", "mnems": [], "method": "none"}
        text = self.run(self.rom580, addr580, max_insn)
        if not text:
            return result
        pat, mask, mnems, _ = self._pattern(text, max_insn)
        if not pat:
            return result
        cy = rom_cy if rom_cy is not None else self.romcy_bytes
        if cy is None:
            return result
        hits: List[int] = []
        n = len(pat)
        for i in range(0, len(cy) - n + 1):
            ok = True
            for j in range(n):
                if mask[j] and cy[i + j] != pat[j]:
                    ok = False
                    break
            if ok:
                hits.append(i)
        result.update({
            "hits": hits, "pattern": hexs(pat), "mask": mask.hex(),
            "mnems": mnems,
            "method": "byte-identical" if 0 not in mask else "semantic (BL/branch operand wildcarded)",
        })
        return result

    def disasm_cy(self, addr: int, count: int = 24) -> str:
        return self.run(self.romcy, addr, count)

    def looks_like_code(self, addr580: int) -> bool:
        # Vector table / tiny addresses and addresses beyond ROM are never gadgets.
        if addr580 < 0x100 or (self.rom58_bytes is not None and addr580 >= len(self.rom58_bytes)):
            return False
        text = self.run(self.rom580, addr580, 12)
        if not text:
            return False
        lines = normalize_disasm_lines(text)
        if not lines:
            return False
        sample = lines[:8]
        # A 'dw' line means the disassembler is looking at mid-instruction bytes:
        # that is data, not a code pointer, regardless of neighbouring opcodes.
        if any(" dw " in line for line in sample):
            return False
        good = 0
        for line in sample:
            if re.match(r"^[0-9A-Fa-f]+:\s+((?:[0-9A-Fa-f]{2}\s+)*[0-9A-Fa-f]{2})\s+[A-Z]", line):
                good += 1
        return good >= max(2, len(sample) // 2)


# --------------------------------------------------------------------------- word conversion


@dataclasses.dataclass
class WordRecord:
    index: int
    offset580: int
    offsetcy: int
    bytes580: bytes
    bytescy: bytes
    lo: int
    hi: int
    bank: int
    variant: int
    addr580: Optional[int]
    addr_cy: Optional[int]
    kind: str
    name: str
    confidence: str
    evidence: str
    requires_review: bool = False
    notes: str = ""
    verification: str = "not-run"

    def as_json(self) -> dict:
        d = dataclasses.asdict(self)
        for key, val in (("offset580", self.offset580), ("offsetcy", self.offsetcy),
                         ("addr580", self.addr580), ("addr_cy", self.addr_cy)):
            d[key] = hx(val, 4) if val is not None else None
        d["bytes580"] = hexs(self.bytes580)
        d["bytes_cy23d"] = hexs(self.bytescy)
        del d["bytescy"]
        d["evidence_source"] = (
            "GADGET_CONVERSION_580_TO_CY23D.md" if self.kind == "gadget" else
            "disdrv fingerprint (580 ROM + CY-23D ROM)" if self.kind == "gadget_fingerprinted" else
            "none (data preserved)"
        )
        return d


class Converter:
    def __init__(self, table: Dict[int, GadgetRow], cy_gadgets: Dict[int, str],
                 dis: Disassembler, source_base: int, target_base: int,
                 font_byte: int, source_font_byte: int):
        self.table = table
        self.cy_gadgets = cy_gadgets
        self.dis = dis
        self.source_base = source_base
        self.target_base = target_base
        self.font_byte = font_byte
        self.source_font_byte = source_font_byte
        self.warnings: List[str] = []

    def _fingerprint_mapping(self, addr580: int) -> Optional[dict]:
        fp = self.dis.find_fingerprint(addr580)
        hits = fp["hits"]
        if not hits:
            return None
        chosen = None
        if len(hits) == 1:
            chosen = hits[0]
        elif addr580 in hits:
            chosen = addr580  # byte-identical at the same numeric address
        else:
            self.warnings.append(
                "0x%05X: ambiguous fingerprint (%d CY hits: %s); left unmapped"
                % (addr580, len(hits), ", ".join(hx(x, 5) for x in hits[:10])))
            return None
        evidence = (
            "disassembly fingerprint via disdrv on 580 ROM at %s: bytes %s (%s), "
            "mnemonics %s; unique CY-23D match at %s verified in %s"
            % (hx(addr580, 5), fp["pattern"], fp["method"],
               " ".join(fp["mnems"]), hx(chosen, 5), os.path.basename(self.dis.romcy))
        )
        return {
            "addr_cy": chosen,
            "name": "fingerprinted: " + " ".join(fp["mnems"][:4]),
            "confidence": "high" if fp["method"] == "byte-identical" else "high (relocated operand)",
            "evidence": evidence,
            "requires_review": fp["method"].startswith("semantic"),
            "notes": "mapping derived from disassembly fingerprint, not from the report table",
        }

    def convert_word(self, index: int, word: bytes) -> WordRecord:
        lo, hi, bank, variant = word[0], word[1], word[2], word[3]
        addr = lo | (hi << 8) | (bank << 16)
        off580 = self.source_base + index * 4
        offcy = self.target_base + index * 4
        out = bytearray(word)
        rec = WordRecord(index, off580, offcy, word, bytes(out), lo, hi, bank, variant,
                         addr if bank <= 3 else None, None, "data", "", "n/a",
                         "bank=0x%02X is not a valid nX-U16 ROM bank; treated as data" % bank
                         if bank > 3 else "no gadget evidence at this address; data preserved")

        if bank > 3:
            self._patch_data(rec, out)
            return rec

        row = self.table.get(addr)
        if row is not None and row.addr_cy is not None:
            cy = row.addr_cy
            rec.kind = "gadget"
            rec.name = row.name
            rec.addr_cy = cy
            rec.confidence = row.confidence
            rec.evidence = row.evidence()
            rec.notes = row.notes
            rec.requires_review = row.confidence == "medium" or "gap" in row.equivalence.lower()
            out[0] = cy & 0xFF
            out[1] = (cy >> 8) & 0xFF
            out[2] = (cy >> 16) & 0xFF
            out[3] = variant  # variant byte is metadata, never invented
            rec.bytescy = bytes(out)
            if cy not in self.cy_gadgets:
                rec.notes += " [CY address not present in cy23d/gadgets.txt - verify before use]"
                rec.requires_review = True
            return rec

        if row is not None and row.addr_cy is None:
            rec.kind = "gadget_unmapped"
            rec.name = row.name
            rec.confidence = "none"
            rec.evidence = row.evidence()
            rec.requires_review = True
            rec.notes = "authoritative report explicitly has NO CY equivalent; 580 bytes preserved"
            return rec

        # Not in the report: disassemble and only map if evidence is conclusive.
        # A non-zero 'variant' byte marks a data value in this chain format (the
        # known gadget words all carry variant 0x00), so never treat one as a pointer.
        if self.dis.enabled:
            if variant == 0 and self.dis.looks_like_code(addr):
                mapped = self._fingerprint_mapping(addr)
                if mapped:
                    rec.kind = "gadget_fingerprinted"
                    rec.addr_cy = mapped["addr_cy"]
                    rec.name = mapped["name"]
                    rec.confidence = mapped["confidence"]
                    rec.evidence = mapped["evidence"]
                    rec.notes = mapped["notes"]
                    rec.requires_review = mapped["requires_review"]
                    cy = mapped["addr_cy"]
                    out[0] = cy & 0xFF
                    out[1] = (cy >> 8) & 0xFF
                    out[2] = (cy >> 16) & 0xFF
                    rec.bytescy = bytes(out)
                else:
                    rec.kind = "pointer_unmapped"
                    rec.name = "unlisted code pointer"
                    rec.confidence = "none"
                    rec.requires_review = True
                    rec.evidence = "disdrv at %s decoded instructions but no unambiguous CY match" % hx(addr, 5)
                    rec.notes = "580 bytes preserved; no CY address asserted"
            else:
                rec.kind = "data"
                rec.evidence = "disdrv at %s does not decode as a return-capable gadget; data preserved" % hx(addr, 5)
        else:
            rec.kind = "pointer_unverified"
            rec.confidence = "none"
            rec.requires_review = True
            rec.evidence = "no disassembly available; not in authoritative table"
            rec.notes = "580 bytes preserved; supply --disdrv/ROMs to enable fingerprinting"

        self._patch_data(rec, out)
        return rec

    def _patch_data(self, rec: WordRecord, out: bytearray) -> None:
        """Relocate embedded base pointers and force the requested font byte."""
        notes = []
        old = self.source_base & 0xFFFF
        new = self.target_base & 0xFFFF
        if old != new:
            for i in range(3):
                if out[i] == (old & 0xFF) and out[i + 1] == (old >> 8) & 0xFF:
                    out[i] = new & 0xFF
                    out[i + 1] = (new >> 8) & 0xFF
                    notes.append("relocated embedded base %s -> %s at byte %d"
                                 % (hx(old), hx(new), i))
                    break
        if out[0] == self.source_font_byte and self.font_byte != self.source_font_byte:
            out[0] = self.font_byte
            notes.append("font byte set to %02X" % self.font_byte)
        rec.bytescy = bytes(out)
        if notes:
            rec.notes = (rec.notes + " | " if rec.notes else "") + "; ".join(notes)

    def convert_chain(self, chain: bytes) -> List[WordRecord]:
        if len(chain) % 4:
            self.warnings.append("chain length %d is not a multiple of 4; trailing %d byte(s) preserved"
                                 % (len(chain), len(chain) % 4))
        records = []
        for i in range(0, len(chain) - 3, 4):
            records.append(self.convert_word(i // 4, chain[i:i + 4]))
        return records


# --------------------------------------------------------------------------- token handling


def convert_token(token: bytes, source_base: int, target_base: int) -> Tuple[bytes, List[str]]:
    """Conservative token conversion: preserve all tokens, relocate embedded base.

    Re-encoding gadget addresses into calculator tokens is intentionally NOT done:
    the token stream is a tokenised expression, and replacing a token byte with an
    arbitrary new byte can create an invalid token on CY-23D.  Affected positions
    are reported so the operator can retype them using the documented Assign-hex
    fields.
    """
    out = bytearray(token)
    notes: List[str] = []
    if source_base != target_base:
        old = source_base & 0xFFFF
        new = target_base & 0xFFFF
        for i in range(len(out) - 1):
            if out[i] == (old & 0xFF) and out[i + 1] == (old >> 8) & 0xFF:
                out[i] = new & 0xFF
                out[i + 1] = (new >> 8) & 0xFF
                notes.append("token offset 0x%02X: relocated embedded base %s -> %s"
                             % (i, hx(old), hx(new)))
    notes.append("all other token bytes preserved verbatim (token decoder is model-specific)")
    return bytes(out), notes


# --------------------------------------------------------------------------- verification


def verify_mapping(rec: WordRecord, report_table: Dict[int, GadgetRow], dis: Disassembler) -> Tuple[str, str]:
    """Return (status, detail). Checks CY ROM bytes/disassembly against evidence."""
    if rec.kind == "data" or rec.addr_cy is None:
        return "n/a", "no CY gadget mapping to verify"
    cy = rec.addr_cy
    row = report_table.get(rec.addr580) if rec.addr580 is not None else None
    expected_bytes: Optional[bytes] = None
    detail = ""
    if row is not None and row.addr_cy == cy:
        data, _mnems, _instrs = parse_disasm_bytes(row.disasm_cy)
        if data:
            expected_bytes = data
            detail = "report table line %d CY disassembly" % row.line_no
    if expected_bytes is None:
        # fingerprint case: compare against the derived pattern with wildcards
        fp = dis.find_fingerprint(rec.addr580)
        if fp["hits"] and cy in fp["hits"]:
            pat = bytes(int(x, 16) for x in fp["pattern"].split())
            mask = bytes.fromhex(fp["mask"]) if fp["mask"] else b""
            if dis.romcy_bytes is not None:
                actual = dis.romcy_bytes[cy:cy + len(pat)]
                if all(not mask[j] or actual[j] == pat[j] for j in range(len(pat))):
                    return "pass", "disassembly fingerprint %s matches at CY %s" % (fp["pattern"], hx(cy, 5))
                return "fail", "fingerprint mismatch at CY %s" % hx(cy, 5)
    if expected_bytes is not None and dis.romcy_bytes is not None:
        actual = dis.romcy_bytes[cy:cy + len(expected_bytes)]
        if actual == expected_bytes:
            text = dis.disasm_cy(cy, max(4, len(expected_bytes) // 2 + 2))
            return "pass", "%s: bytes %s match CY ROM; disasm: %s" % (
                detail, hexs(expected_bytes), " / ".join(normalize_disasm_lines(text)[:4]))
        return "fail", "%s: expected %s got %s at CY %s" % (
            detail, hexs(expected_bytes), hexs(actual), hx(cy, 5))
    if not dis.enabled:
        return "not-run", "disdrv/ROMs unavailable"
    return "unverified", "no machine-checkable evidence extracted; inspect manually"


# --------------------------------------------------------------------------- output


def write_outputs(out_dir: str, chain_cy: bytes, token_cy: bytes,
                  records: Sequence[WordRecord], descriptor: dict, log_lines: Sequence[str]) -> Dict[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    paths = {
        "chain_bin": os.path.join(out_dir, "chain_cy23d.bin"),
        "chain_hex": os.path.join(out_dir, "chain_cy23d.hex"),
        "token_bin": os.path.join(out_dir, "token_d180_cy23d.bin"),
        "token_hex": os.path.join(out_dir, "token_d180_cy23d.hex"),
        "json": os.path.join(out_dir, "conversion_descriptor.json"),
        "log": os.path.join(out_dir, "verification.log"),
    }
    with open(paths["chain_bin"], "wb") as fh:
        fh.write(chain_cy)
    base = parse_int(str(descriptor["base"]["cy23d_addr"]))
    with open(paths["chain_hex"], "w", encoding="utf-8") as fh:
        for i in range(0, len(chain_cy), 16):
            fh.write("%04X: %s\n" % (base + i, hexs(chain_cy[i:i + 16])))
    with open(paths["token_bin"], "wb") as fh:
        fh.write(token_cy)
    with open(paths["token_hex"], "w", encoding="utf-8") as fh:
        fh.write("%s\n" % hexs(token_cy))
    with open(paths["json"], "w", encoding="utf-8") as fh:
        json.dump(descriptor, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(paths["log"], "w", encoding="utf-8") as fh:
        fh.write("\n".join(log_lines) + "\n")
    return paths


# --------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Convert an fx-580VN X ROP chain to CY-23D with evidence-backed gadget mappings.")
    p.add_argument("input", nargs="?", help="input text file in the supplied format")
    p.add_argument("--chain-hex", help="raw chain bytes as hex; may start with '<ADDR>: '")
    p.add_argument("--token-hex", help="raw D180 token bytes as hex")
    p.add_argument("--chain-addr", default=hx(DEFAULT_SOURCE_CHAIN_ADDR),
                   help="580 chain start address (default E9E0)")
    p.add_argument("--token-addr", default=hx(DEFAULT_TOKEN_ADDR), help="token address (default D180)")
    p.add_argument("--base", default=hx(DEFAULT_TARGET_BASE), help="CY-23D output base (default E9D4)")
    p.add_argument("--font-byte", default="0E", help="font byte to force (default 0E, fixed font)")
    p.add_argument("--source-font-byte", default="0E", help="font byte used by the source chain (default 0E)")
    p.add_argument("--out-dir", default=DEFAULT_OUT_DIR, help="output directory")
    p.add_argument("--report", default=DEFAULT_REPORT, help="authoritative conversion report markdown")
    p.add_argument("--cy-gadgets", default=DEFAULT_CY_GADGETS, help="CY-23D gadgets.txt for cross-check")
    p.add_argument("--rom580", default=DEFAULT_ROM_580, help="fx-580VN X ROM (for disassembly evidence)")
    p.add_argument("--romcy", default=DEFAULT_ROM_CY, help="CY-23D ROM")
    p.add_argument("--disdrv", default=DEFAULT_DISDRV, help="nX-U16 disassembler binary")
    p.add_argument("--no-disasm", action="store_true", help="disable disassembly-based classification")
    p.add_argument("--verify", action="store_true", help="verify every converted gadget against the CY ROM")
    p.add_argument("--strict", action="store_true", help="fail if any gadget is unmapped or needs review")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.input and not args.chain_hex:
        print("error: provide an input file or --chain-hex", file=sys.stderr)
        return 2

    try:
        source_base = parse_int(args.chain_addr)
        target_base = parse_int(args.base)
        token_addr = parse_int(args.token_addr)
        font_byte = parse_int(args.font_byte) & 0xFF
        source_font_byte = parse_int(args.source_font_byte) & 0xFF

        if args.input:
            parsed = parse_input_file(args.input)
            chain = parsed.chain
            token = parsed.token
            if args.chain_hex:
                chain = extract_hex_bytes(args.chain_hex.split(":", 1)[-1])
            if args.token_hex:
                token = extract_hex_bytes(args.token_hex.split(":", 1)[-1])
            input_desc = os.path.abspath(args.input)
            meta = parsed.meta
        else:
            chain = extract_hex_bytes(args.chain_hex.split(":", 1)[-1])
            token = extract_hex_bytes(args.token_hex.split(":", 1)[-1]) if args.token_hex else b""
            input_desc = "--chain-hex/--token-hex"
            meta = {}

        if not chain:
            raise ValueError("chain is empty")

        table = load_report_table(args.report)
        cy_gadgets = load_cy_gadget_set(args.cy_gadgets)
        dis = Disassembler(args.disdrv, args.rom580, args.romcy, not args.no_disasm)
        conv = Converter(table, cy_gadgets, dis, source_base, target_base, font_byte, source_font_byte)
        records = conv.convert_chain(chain)

        token_cy, token_notes = convert_token(token, source_base, target_base)
        chain_cy = b"".join(r.bytescy for r in records)
        # Preserve any trailing bytes that did not form a full 4-byte word.
        chain_cy += chain[len(records) * 4:]

        log_lines = []
        verify_counts = {"pass": 0, "fail": 0, "other": 0}
        for rec in records:
            if args.verify:
                status, detail = verify_mapping(rec, table, dis)
                rec.verification = status
                key = "pass" if status == "pass" else ("fail" if status == "fail" else "other")
                verify_counts[key] += 1
                log_lines.append("word %3d %s 580=%s CY=%s %-7s %s"
                                 % (rec.index, rec.kind, hx(rec.addr580 or 0, 5),
                                    hx(rec.addr_cy or 0, 5), status, detail))
            else:
                log_lines.append("word %3d %s 580=%s CY=%s %s"
                                 % (rec.index, rec.kind, hx(rec.addr580 or 0, 5),
                                    hx(rec.addr_cy or 0, 5), rec.evidence))

        counts: Dict[str, int] = {}
        for rec in records:
            counts[rec.kind] = counts.get(rec.kind, 0) + 1
        review = [r.index for r in records if r.requires_review]
        descriptor = {
            "tool": os.path.abspath(__file__),
            "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "input": {"path": input_desc, "chain_len": len(chain),
                      "chain_addr": hx(source_base), "token_addr": hx(token_addr),
                      "token_len": len(token), "metadata": meta},
            "base": {"580_addr": hx(source_base), "cy23d_addr": hx(target_base),
                     "shift": target_base - source_base},
            "font_byte": "%02X" % font_byte,
            "sources": {
                "conversion_report": os.path.abspath(args.report),
                "cy_gadget_list": os.path.abspath(args.cy_gadgets),
                "rom_580": os.path.abspath(args.rom580),
                "rom_cy23d": os.path.abspath(args.romcy),
                "disassembler": os.path.abspath(args.disdrv) if dis.enabled else None,
            },
            "statistics": {
                "words": len(records),
                "by_kind": counts,
                "requires_review": review,
                "verification": verify_counts if args.verify else None,
                "warnings": conv.warnings,
            },
            "chain": {
                "bytes580_hex": hexs(chain),
                "bytes_cy23d_hex": hexs(chain_cy),
                "words": [r.as_json() for r in records],
            },
            "token": {
                "addr": hx(token_addr),
                "bytes580_hex": hexs(token),
                "bytes_cy23d_hex": hexs(token_cy),
                "notes": token_notes,
                "warning": ("Token bytes are preserved verbatim except for embedded base-address "
                            "relocation. Bytes that encode gadget addresses in the tokenised "
                            "expression cannot be safely byte-substituted; retype the Assign-hex "
                            "fields if the corresponding gadget address changed."),
            },
        }

        paths = write_outputs(args.out_dir, chain_cy, token_cy, records, descriptor, log_lines)

        print("Converted %d words -> %s" % (len(records), paths["chain_hex"]))
        print("  kinds: " + ", ".join("%s=%d" % kv for kv in sorted(counts.items())))
        print("  token: %s (%d bytes)" % (paths["token_hex"], len(token_cy)))
        print("  JSON:  %s" % paths["json"])
        if verify_counts["fail"]:
            print("  VERIFICATION FAILURES: %d (see %s)" % (verify_counts["fail"], paths["log"]))
        for w in conv.warnings:
            print("  WARNING: " + w, file=sys.stderr)
        if review:
            print("  REVIEW: %d word(s) need review: %s" % (len(review), review), file=sys.stderr)
        if args.strict and (review or verify_counts["fail"]):
            return 3
        return 0
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
