# Math test — fx-580VN X CWiz app

A small interactive expression evaluator that runs as CWiz mode slot 13
("Math test") on the fx-580VN X. It is a firmware patch app, **not** a ROM
modification: the stock firmware supplies the UI shell and the CWiz runtime,
and this package compiles one app into the reserved slot.

Source layout (all files are UTF-8, no BOM):

| File | Role |
|---|---|
| `main.cwiz` | App entry, key handling, screen layout |
| `math_vars.cwiz` | Variable store, Ans handling, reserved-RAM addresses |
| `math_math.cwiz` | Integer hundredths math (`mi_*` helpers) |
| `math_tokens.cwiz` | One-byte token stream, tokenizer, legacy `expr_render` |
| `math_parser.cwiz` | Recursive-descent evaluator |
| `math_fmt.cwiz` | **The formatting module** — numbers, expression text, variable view |
| `docs/keys.md` | Full SHIFT/ALPHA keymap, implemented vs known-but-unimplemented |
| `tools/` | Model builder and headless driver used by `make pretest` |

## Build and run

From this directory:

```
cd /Volumes/Code/Wiz/mathapp
make build                  # -> build/math-test.bin (wizc --cwapp)
make model                  # -> build/model (stock model + patched ROM)
make run                    # open CasioEmuMsvc with that model
make pretest                # headless key-driver evidence run
make clean
```

Direct compiler invocation (used for the formatting-module check):

```
wizc --cwapp -o /Users/kin/Desktop/Wiz/temp/uifmt/check.bin \
    /Volumes/Code/Wiz/mathapp/main.cwiz
```

`wizc` prints a harmless warning that the firmware has one 48×23 icon per mode
and will use the unselected image; the menu draws its own selection highlight.
`make build` writes only into `mathapp/build/`; do not commit build artifacts.

## Key usage

The authoritative matrix derivation and every secondary legend are in
[`docs/keys.md`](docs/keys.md). The short version:

* **Digits**, `.`, `+ − × ÷`, `x^`, `√`, `x²`, `log`, `ln`, `x⁻¹`, `sin`, `cos`,
  `tan`, `(−)` build an expression. `EXE` evaluates and commits to `Ans`;
  `DEL` backspaces one character; `AC` clears everything.
* **STO** followed by a variable key inserts the STO arrow and that variable.
  The arrow is a single visible `>` character, so `9 STO A` shows `9>A`.
  Press `EXE` to actually store the value.
* **ALPHA + key** inserts a variable: A=(−), B=°′″, C=x⁻¹, D=sin, E=cos,
  F=tan, x=`(`, y=`)`, Z=S<=>D, M=M+, PreAns=Ans.
  `ALPHA+CALC` inserts a visible `=` token (display only; evaluation ignores it).
* **SHIFT** implements: STO=RECALL (variable view), √=³√, x²=x³, x^=√,
  log=10^x, ln=e^x, (−)=log, and sin/cos/tan=asin/acos/atan (degrees).
  All other SHIFT legends are known but not implemented and fall through to
  the base operation.
* The first key press after launch is swallowed: the shortcut key that opened
  the app is still held on entry.

## Examples

| Keys | Display / result |
|---|---|
| `1` `+` `2` `EXE` | expression `1 + 2`; `Ans` becomes `3.00` |
| `SHIFT+x^` `9` `EXE` | expression `sqrt 9`; `Ans` becomes `3.00` |
| `9` `STO` `ALPHA+(−)` `EXE` | expression `9>A`; `A` becomes `9.00` |
| `SHIFT+STO` | two-column variable view; any key returns |
| `AC` | clears tokens, `Ans`, and the error flag |

`ALPHA+(−)` is the A key; plain `STO` followed by `(−)` also works. In the
variable view, values are shown as `NAME=value` with exactly two decimals.

## Memory layout

Declared in `math_vars.cwiz`; see `PIN_RESERVED` there for the `#avoidmem`
migration status.

| Range | Size | Use |
|---|---|---|
| `0xD16C..0xD175` | 10 B | `Ans` result word (low 16 bits; hundredths) |
| `0xD180..0xD247` | 104 B | Token/input stream: byte 0 = payload length (max 100), then one-byte tokens; `T_DEC` is followed by whole and hundredths bytes |
| `0xD31A..0xD391` | 120 B | 12 variable slots × 10 B; low word = value (M, Ans, A–F, x, y, PreAns, Z) |
| `0xD600..0xD6FF` | 256 B | Reserved for future algorithm data (~100 lines) |

`PIN_RESERVED` is `1`: `wizc` 2.1.0 supports `#avoidmem`, so the four windows
are excluded from auto-placement and additionally pinned with `[[at]]`.
Byte access still goes through `peek()`/`poke()` via `rb()`/`wb()`.
Ordinary app globals are auto-placed by the compiler (26 words in the
current build).

## Formatting module API (`math_fmt.cwiz`)

`math_fmt.cwiz` is the single formatting module: no textbook formatter, no
decoded/encoded glyph streams — function and variable names are real C string
literals and the STO arrow is the plain `>` glyph.

```
void fmt_fixed(char *b, int v)            // 300 -> "3.00", -125 -> "-1.25", error -> "ERR"
int  fmt_expr(char *b, int cap)           // token stream -> readable string; returns length
int  fmt_expr_draw(int x, int y)          // token stream -> LCD; returns ending x
int  fmt_value_draw(int x, int y, int v)  // two-decimal value -> LCD
int  fmt_result_draw(int x, int y, int v) // same, "ERR" when math_error
char *fmt_var_name(int id)                // "A" ... "PreAns"
char fmt_var_letter(int id)               // one glyph
int  fmt_len(char *s)
void fmt_vars_draw(void)                  // SHIFT+STO mini view
```

`fmt_fixed` preserves the original signature and error behavior. The module
depends on `math_vars.cwiz` (addresses, `VAR_*`, `var_read`),
`math_math.cwiz` (`math_error`) and `math_tokens.cwiz` (`T_*` constants), and
does **not** reuse that file's `out_*` helpers.

**Integration status:** the module compiles as-is but `main.cwiz` still draws
with its own local `draw_expr` / `draw_vars` / Ans block. The integration agent
will wire `math_fmt.cwiz` in if needed (replace those blocks with
`fmt_expr_draw`, `fmt_vars_draw`, `fmt_result_draw`, and drop the now-duplicated
`out_*` / `expr_render` helpers from `math_tokens.cwiz`). Passing a global
`char` array to `print()`/`text()` is unreliable on this compiler, which is why
the display path uses `glyph()`/`num()`/literals and why `fmt_expr()` is a
string API rather than the current screen path.

## Honest limitations

* All arithmetic is signed 16-bit integer **hundredths**; no floating point,
  scientific notation, complex numbers, fractions, or units. Results outside
  ±327.67 are clamped or flagged `ERR`.
* The parser accepts `( )` tokens but does not use them for grouping; there is
  no implicit multiplication, and a function's argument is one term/power,
  not a parenthesized subexpression.
* Trig works in degrees only; inverse trig returns degrees. `x^y` is limited
  to whole-number exponents (fractional exponents produce an error/clamp).
* Only a small subset of the calculator's secondary legends is implemented;
  see the §3 table in `docs/keys.md` for the complete known/not-implemented
  list.
* The editor has no cursor, history, or insert mode; `DEL` removes from the
  end, `AC` starts over. The token buffer holds 100 bytes / 40 tokens.
* The variable view shows a fixed two-column grid; long names such as
  `PreAns` fit, but there is no scrolling or editing from that screen.
* `ALPHA+CALC`'s `=` is cosmetic: it is stored and rendered but does not change
  evaluation.
* `wizc`'s icon warning is expected; the app does not ship its own icon.
