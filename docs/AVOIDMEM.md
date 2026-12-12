# `#avoidmem` — reserving RAM against auto-placement

`#avoidmem` is a CWiz compiler directive that marks an **inclusive** 16-bit RAM
address range as off-limits to the compiler's automatic RAM allocator. It is
the mirror image of `[[at(addr)]]`: avoidmem says "do not put anything here
automatically", while `[[at]]` says "put this symbol exactly here" — including
inside an avoided range.

The directive is available for the `cw` (580) and `cwapp` (fx-580VN X firmware
app) targets. It is a CWiz directive (Wiz `.wz` sources use `#` for comments).

## Syntax

```
#avoidmem START END
```

* `START` and `END` use the shared directive number grammar: decimal or
  `0x`-prefixed hexadecimal (for example `0xD000` or `53248`).
* Both endpoints are 16-bit addresses (`0x0000`..`0xFFFF`).
* The range is **inclusive**: `#avoidmem 0xD000 0xD16B` reserves 364 bytes,
  `0xD000` through `0xD16B`.
* `START <= END` is required.
* The whole range must lie inside the target's RAM window
  `[target.ram_lo, target.var_limit)`:

  | target | accepted window | allocator window |
  |---|---|---|
  | `cw` | `0xD000..0xDDD2` | globals/arrays start at `0xD000` |
  | `cwapp` | `0xD000..0xEDFF` | globals/arrays start at `0xE820` |

  For `cwapp` the RAM window starts below `var_base` on purpose: the app stack
  lives at `0xD16C..0xDBCF`, so the documented example
  `#avoidmem 0xD000 0xD16B` is legal even though no global would land there.

Multiple `#avoidmem` lines are allowed. Overlapping, duplicate and adjacent
ranges are merged into one sorted, disjoint exclusion list; there is no limit
on the number of lines. Directives inside an inactive `#if` branch are ignored.

## Effect on allocation

The allocator keeps a single exclusion list made of `target.reserved_ram` plus
all merged `#avoidmem` ranges. When placing any auto-allocated symbol — global,
array, local, compiler temporary, or the hidden cwapp `#preserve` state block —
it advances the allocation cursor past any exclusion the symbol would overlap,
exactly as it already does for hardware-reserved RAM.

Explicit `[[at(addr)]]` pins are **not** restricted by `#avoidmem`. A pinned
symbol is still checked against hardware-reserved RAM, alignment, the target
RAM limit and other pinned symbols; once pinned it is recorded in the pinned
list, so auto-placed symbols skip it in addition to skipping the avoided range.

Example:

```c
#for 580
#avoidmem 0xD004 0xD00F
[[at(0xD006)]] int mirrored;   // explicit pin inside the avoided range
int a, b, c;                  // a=0xD000, b=0xD002, c=0xD010
void main() { }
```

Without the `#avoidmem` line `c` would be placed at `0xD004`. With it, `c` is
moved just past the end of the range to `0xD010`; `mirrored` stays at `0xD006`.

On `cwapp` the same pattern uses the global window:

```c
#for 580
#cwapp
#avoidmem 0xE824 0xE82F
[[at(0xE826)]] int mirrored;
int a, b, c;                  // a=0xE820, b=0xE822, c=0xE830
void main() { }
```

`#preserve` is independent: it snapshots/ restores RAM at runtime and is not
an allocation exclusion. It can be combined with `#avoidmem` freely.

## Diagnostics

| code | cause |
|---|---|
| `directive.avoidmem-argument` | wrong number of arguments, bad number, or an address above `0xFFFF` |
| `directive.avoidmem-range` | `START > END`, or the range is outside the target RAM window |

Diagnostics include the source line and a hint, for example:

```
smoke.cwiz:2: error: #avoidmem start D010 is greater than end D004 [directive.avoidmem-range]
   2 #avoidmem 0xD010 0xD004
   help: write the lower address first
```

The directive is registered in the shared table (`compiler/src/directives.cpp`)
so `wizlint` recognises it; the CWiz preprocessor keeps the line in its output
so `-E` and diagnostic line numbers stay unchanged. Validation and merging
happen in the CWiz allocator (`compiler/src/cwiz.cpp`), where the resolved
target is available.

## Tests

`tests/test_avoidmem.cpp` builds the standalone `avoidmem_tests` target (also
registered with CTest as `avoidmem`). It checks both targets: baseline
placement, exclusion, explicit pins inside the range, merging, decimal
addresses, inactive conditionals, `#preserve` interaction, and all validation
errors.
