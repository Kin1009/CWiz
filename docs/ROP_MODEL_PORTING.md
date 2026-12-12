# Porting the CWiz ROP compiler to a new CWX / CWII model

The integrated ROP compiler is model-driven.  It no longer contains
`if (model == "580" || model == "880")` launcher logic: `#for <model>` is
resolved against the RAC model directories found on disk, and every address
used to build a chain or a launcher comes from a descriptor or from ROM
disassembly evidence.

This document describes the descriptor schema, the exact `#for` syntax, and
the launcher-translation pipeline (the canonical 880 launcher is disassembled,
its gadgets are translated by signature, and the RAC source is recompiled).

## 1. Model discovery

At start-up the compiler builds a registry by scanning:

```
<repo>/tools/rac-compiler/*/config.json
```

Candidate repository roots come from `RAC_COMPILER` (parent directory),
`WIZ_ROOT`, `WIZ_DATA_DIR`, and the current directory plus its ancestors.
No model name is hardcoded in C++; the built-ins (`580`, `880`, `cy23d`) are
only *default values* for the directories `580vnx`, `880btg`, `cy23d`, and an
on-disk override can change any of them.

Each discovered directory contributes the following id keys (all
case-insensitive, with `-`, `_` and spaces ignored):

| Directory | `#for` id(s) accepted |
|---|---|
| `580vnx` | `580`, `580vnx`, `cw`, `fx580vnx` |
| `880btg` | `880`, `880btg`, `cwii`, `880btg2` |
| `cy23d` | `cy23d`, `cy23dcwapp` |
| `991cnx_vf` | `991cnx_vf`, `991cnxvf` |
| `570vnp2` | `570vnp2` |
| `fx92b` | `fx92b` |

Unknown ids are a hard error with a message naming the expected directory
layout, not a silent fallback to 580.

## 2. `#for` usage

```c
#rop
#for 991cnx_vf          // canonical id or any directory name above
#org E9E0               // optional; default comes from the descriptor
#launcher common        // default; family-shaped launcher
#launcher simple        // pop-er14 stub
#launcher 0xD180        // stub at an explicit address
#launcher common E9E0 D730   // explicit backup / main
int main() { render(); }
```

* `#for` must appear on its own line.  It selects the gadget database, the
  default `#org`, the default launcher address, the memcpy wrapper and the
  launcher shape.  It may also be supplied by the compiler driver (`wizc
  --model <id>`); the command line id is canonicalised through the same
  registry.
* Section headers `#for cw`, `#for cwii`, `#for all` keep their existing
  meaning.  A newly discovered model's `#for <id>` header is translated to its
  family's section (`cw` or `cwii`) for section selection only; the model id
  itself is preserved for the emitter.
* For models in the 580 family the common launcher copies the payload from
  `#org` to `exec_main` (default `D730`) and runs there.  For 880-family models
  the payload executes in place and the launcher is the short 880 stub.

## 3. Descriptor schema

### 3.1 `config.json` (RAC's own file, always required)

Only one field is consumed by the ROP compiler:

| Field | Meaning | Example |
|---|---|---|
| `overflow_initial_sp` | default ROP scratch base (`#org`) | `59872` = `0xE9E0` |

For 880-family models the verified payload home is
`overflow_initial_sp + 0x30` (`880btg`: `0xE300` -> `0xE330`).  All other RAC
fields (charset tables, disassembly file names, ...) are left to RAC.

### 3.2 `gadgets.txt` / `labels.txt` / `disas.txt` (ROM evidence)

The compiler reads these files itself; no Python tool is required.

* `gadgets.txt` / `labels.txt` are layered over the documented family gadget
  table.  Model entries win, so every address used by the emitter is backed by
  that model's disassembly.  The family table only supplies gadget *names* the
  model does not register, and that fallback is recorded in the descriptor.
* `disas.txt` is scanned for the translated 880 pivot by byte signature
  (see section 4).

### 3.3 `rop_model.json` (optional override, recommended for new models)

All fields are optional; values are hexadecimal strings or integers.

```json
{
  "id": "mynewmodel",
  "family": "880",              // "580" (default) or "880"
  "db_family": "880",           // embedded gadget DB used as a name fallback
  "org": "0xE330",
  "launcher_base": "0x9268",
  "exec_main": "0xD730",
  "exec_at_main": false,
  "memcpy_wrapper": "13EA6",
  "pivot_gadget": "0x22856",
  "pivot_call": "322856",
  "launcher": {
    "shape": "880",
    "trigger": "hex fd 26",
    "trigger_bytes": [253, 38],
    "setup": [],
    "copy": [],
    "pivot": ["eval(pr_backup(main) - 2)", "call {pivot}"],
    "simple": ["pop er14", "eval(pr_org(main) - 2)", "sp = er14, pop er14"]
  },
  "gadget_aliases": { "launcher_copy": "memcpy_indr" }
}
```

`{pivot}`, `{wrapper}` and `{code}` in launcher lines are substituted at
render time from `pivot_call`, `memcpy_wrapper` and the RAC length code.

### 3.4 `launcher.json` (optional translated-launcher evidence)

A model may instead ship the launcher analysis produced by its porting tool.
Recognised keys (see `tools/rac-compiler/fx92b/launcher.json`):

| Key | Effect |
|---|---|
| `derived_from` containing `880` | selects the 880 family |
| `trigger.bytes` | raw launcher prefix, e.g. `"FD 26"` |
| `pivot.target` | translated pivot address, e.g. `"0x22856"` |
| `launcher_base` | launcher placement address |
| `launcher_bytes` | fallback when `pivot` is absent; the last four bytes are decoded as a chain word |

`rop_model.json` is applied after `launcher.json` and wins on conflicts.

## 4. How launcher translation works

The canonical 880 common launcher is eight bytes:

```
FD 26                      input-area token prefix
<backup - 2>               E3 2E  for the default #org E330
C0 75 32 30                chain word calling the pivot at 0x275C0
```

`880btg/disas.txt` shows the gadget at `0x275C0`:

```
275C0  mov sp,er14   A1EA
275C2  pop er14      FE1E
275C4  pop pc        F28E
```

Translation steps:

1. **Disassemble / read the model ROM.**  `disas.txt` in the model directory is
   the committed linear sweep (produced with `cwii_rom_tool.py`, `nxu16.py` or
   an equivalent tool).  The compiler consumes the text directly, so it works
   when those Python tools are not installed.
2. **Signature match.**  Scan for three consecutive instructions whose bytes
   are `A1EA FE1E F28E` (either byte order, as `cy23d` prints low byte first).
   The mnemonic can differ: `fx92b` decodes `EA A1` as `mov sp, r0`, yet the
   bytes are the same gadget.  To disambiguate the several short matches in a
   large ROM, prefer the one followed by the context of the canonical 880
   gadget: `L R0,+8h[ER8]` (`90880008` / `88900800`) then `CMP R0,R7`
   (`8077` / `7780`).  `fx92b` inserts an extra `MOV R0,#08h` between them;
   the matcher allows that.  This finds exactly `0x22856` on `fx92b` and
   `0x275C0` on `880btg` from `disas.txt` alone.
3. **Cross-check with the gadget table.**  In the 580 family, prefer the
   address registered as `sp = er14,pop er14` in `gadgets.txt` (RAC resolves
   the pivot by name there).  In the 880 family, prefer the byte-signature hit
   and emit `call <0x300000 | addr>`; for the canonical model this reproduces
   `call 3275C0`.
4. **Recompile.**  The RSC launcher template is rendered from the descriptor
   and fed to `rac.py <model-dir>`, which emits the final launcher bytes.
   The direct emitter uses the same `pivot_addr` with `emit_gadget()`.

Every derivation records its provenance in `pivot_evidence` and
`memcpy_evidence` ("gadgets.txt 24A06 ...", "launcher.json pivot.target ...",
"family default ...").  Nothing is synthesised: if no evidence exists the
compiler reports the documented family default in `pivot_evidence`.

Worked example — `fx92b`:

```
launcher.json pivot.target = 0x22856   (byte-exact 12-byte match with 880)
pivot_call                 = 0x300000 | 0x22856 = 322856
RSC                        = hex fd 26 / eval(pr_backup(main) - 2) / call 322856
direct launcher            = FD 26 2E E3 56 28 32 30
```

`emit_gadget(0x22856)` produces `56 28 32 30`: `0x56`, `0x28`, segment byte
`0x32` (segment 2), call variant `0x30`.  This is byte-for-byte the launcher in
`fx92b/launcher.json`.  Note that RAC itself adds its input-area segment offset
when it compiles `@section.launcher`, so production bytes have `0x62` in the
third byte (`fd262ee356286230`); the same difference already exists for the
880 model and is not a regression.

## 5. Adding a new model

1. Create `tools/rac-compiler/<model>/` with `config.json`, `gadgets.txt`,
   `labels.txt`, `disas.txt` and `extensions.txt` (RAC requires them).
   No compiler source change is needed.
2. If the model is an 880 sibling, add `launcher.json` following `fx92b`, or
   add `rop_model.json` with `"family": "880"` and the translated pivot.
   For a 580 sibling, the defaults are correct; record any different `#org`,
   launcher address or wrapper in `rop_model.json`.
3. Compile a smoke test through the library API (`wiz::build_rop`,
   `wiz::rop_source_to_rsc`, `wiz::build_rop_rac`) with the new id, or run the
   suite, which now iterates every discovered model automatically:

   ```sh
   cmake --build build --target wizc wiztests -j8
   ./build/wiztests | grep "model <model>"
   ```

   The `wizc` CLI now accepts any registered model id directly:
   `wizc --target <model> --emit-rsc file.cwiz` resolves the id through
   `wiz::rop_model::resolve_model()` in `main_wizc.cpp`, passes the canonical
   id to `rop_source_to_rsc`/`build_rop_rac`, and keeps the model's family
   target (`cw`/`cwii`) for the RAM map.  Example:

   ```sh
   wizc --target fx92b --emit-rsc -o program.rsc program.cwiz
   python3 tools/rac-compiler/rac.py fx92b program.rsc
   ```

   The source's own `#for` directive must name the same model (e.g.
   `#for fx92b`) so the family check agrees.  No C++ change is needed for a
   newly added model directory.

4. Verify the gadget addresses in the emitted chain against your ROM dump /
   `label_map.md` before trusting the model on hardware.  The compiler can
   translate the launcher; it cannot prove that the delivery primitive works.

## 6. Compatibility and tests

`wiztests` contains:

* a loop over **every** directory under `tools/rac-compiler/` that loads its
  descriptor and compiles a chain plus launcher;
* byte-exact golden launchers and payload signatures for 580 and 880, and the
  unchanged RAC launcher source text for both;
* an `fx92b` check that compares the emitted direct launcher with the bytes in
  its `launcher.json`;
* an override test that builds an unknown model directory with only
  `config.json` + `rop_model.json` and checks the resulting descriptor.

The existing RAC goldens (SHA-256 of the compiled payload/launcher for the
committed examples) are unchanged: `arrow_keys.cwiz` launcher hash
`d47950ca...be95d0`, payload hash `3472dd6d...f8f5da56`.
