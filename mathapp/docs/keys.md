# Math test — key map and legends

Sources: `firmware-re/fx580/docs/rop-keymap.md` (verified 49-key matrix,
raw scancodes and FCxx), `firmware-re/fx580/docs/keys.md` (scanner details),
`compiler/src/wiz.cpp` (`CW_KEY_CONSTS` at lines 45–62), and the authoritative
high-resolution keymap image supplied for this app. Blue (Base-N) and purple
(Complex) legends are deliberately ignored.

This file is the authoritative key reference for the CWiz `#cwapp 13 "Math test"`
app. It records both what the calculator physically has and what the app
actually implements; the two are **not** the same (see §4).

## 1. Encoding

A physical key has KI line `0..7` and KO line `0..6`.

```
raw scancode = (1 << KI) | ((1 << KO) << 8)
key-ID index = (7 - KO) * 8 + (7 - KI)      // compiler K_* constants
```

Example: `SHIFT` is KI7/KO0, raw `0x0180`, FCxx `FC29`, index `56 = K_SHIFT`.
`key()` returns that index; `key_down(k)` tests it directly. Because the
scanner finds the lowest index first, SHIFT/ALPHA mask keys pressed with
them, so this app uses `find_secondary()` (explicit `key_down()` probes) to
recover chords.

## 2. Exact base map (`0:7B0E`)

`KI\KO` cells show `FCxx/ID` — physical name — compiler `K_*` constant where
one exists. `--` is unpopulated.

| KI | KO0 | KO1 | KO2 | KO3 | KO4 | KO5 | KO6 |
|---|---|---|---|---|---|---|---|
| 0 | `0031` 1 `K_1` (63) | `0032` 2 `K_2` (55) | `0033` 3 `K_3` (47) | `00A6` + `K_PLUS` (39) | `00A7` − `K_MINUS` (31) | -- | `FC30` EXE `K_EXE` (15) |
| 1 | `0034` 4 `K_4` (62) | `0035` 5 `K_5` (54) | `0036` 6 `K_6` (46) | `00A8` × `K_MUL` (38) | `00A9` ÷ `K_DIV` (30) | -- | `0041` Ans `K_ANS` (14) |
| 2 | `0037` 7 `K_7` (61) | `0038` 8 `K_8` (53) | `0039` 9 `K_9` (45) | `FC3E` DEL `K_DEL` (37) | `FC26` AC (29, see note) | -- | `002D` ×10^x `K_EXP` (13) |
| 3 | `FC2B` STO `K_STO` (60) | `FC38` ENG `K_ENG` (52) | `0060` ( `K_LPAREN` (44) | `00D0` ) `K_RPAREN` (36) | `FC3A` S<=>D `K_SD` (28) | `FC2E` M+ `K_MPLUS` (20) | `002E` . `K_DOT` (12) |
| 4 | `00C0` (−) `K_NEG` (59) | `FC36` °′″ `K_DEG` (51) | `FC54` x⁻¹ `K_INV` (43) | `0077` sin `K_SIN` (35) | `0078` cos `K_COS` (27) | `0079` tan `K_TAN` (19) | `0030` 0 `K_0` (11) |
| 5 | `FC50` fraction `K_FRAC` (58) | `FC53` √ `K_SQRT` (50) | `FC55` x² `K_SQUARED` (42) | `FC52` x^ (34, see note) | `FC5B` log `K_LOG` (26) | `0075` ln `K_LN` (18) | -- |
| 6 | `FC01` OPTN `K_OPTN` (57) | `FC3C` CALC `K_CALC` (49) | `FC1F` ← `K_LEFT` (41) | `FC1D` ↓ `K_DOWN` (33) | `FC5D` ∫ `K_INTEGRAL` (25) | `0048` x (17) | -- |
| 7 | `FC29` SHIFT `K_SHIFT` (56) | `FC28` ALPHA `K_ALPHA` (48) | `FC1C` ↑ `K_UP` (40) | `FC1E` → `K_RIGHT` (32) | `FC24` MENU `K_MENU` (24) | -- | -- |

Raw scancodes by row (hex, little-endian 16-bit word):

```
KI0  0101 0201 0401 0801 1001 --   4001
KI1  0102 0202 0402 0802 1002 --   4002
KI2  0104 0204 0404 0804 1004 --   4004
KI3  0108 0208 0408 0808 1008 2008 4008
KI4  0110 0210 0410 0810 1010 2010 4010
KI5  0120 0220 0420 0820 1020 2020 --
KI6  0140 0240 0440 0840 1040 2040 --
KI7  0180 0280 0480 0880 1080 --   --
```

Arrow names use the corrected orientation from `rop-keymap.md`:
`FC1C`=UP (`0x0480`), `FC1D`=DOWN (`0x0840`), `FC1E`=RIGHT (`0x0880`),
`FC1F`=LEFT (`0x0440`).

**Compiler constant discrepancy.** `CW_KEY_CONSTS` maps `K_AC` to 34, which
is the matrix index of the physical x^ key (KI5/KO3); it has no `K_POWER`.
The app therefore derives both from the matrix:

```
#define K_AC_MATRIX    29   // KI2/KO4, physical AC
#define K_POWER_MATRIX 34   // KI5/KO3, physical x^ (compiler's K_AC value)
```

All other constants used by the app match the compiler table.

## 3. SHIFT / ALPHA legends (authoritative image)

Base key → SHIFT legend / ALPHA legend, with the app's current status.
"Yes" means `handle_key()` in `main.cwiz` produces the secondary function;
"No" means the legend is known but the key falls through to its base
operation or is ignored.

| Base key | SHIFT | ALPHA | In app |
|---|---|---|---|
| OPTN | — | — | No (no secondary) |
| CALC | SOLVE | `=` | SHIFT No; ALPHA **Yes** (visible `=` token) |
| ∫ | d/dx | `:` | No |
| x (top-right) | Σ | (Complex) | No |
| fraction | fraction template | ÷R | No |
| √ | ³√ | `(` template | SHIFT **Yes** (cube root); ALPHA No |
| x² | x³ | DEC (Base-N) | SHIFT **Yes**; ALPHA No (Base-N) |
| x^ | √■ | HEX (Base-N) | SHIFT **Yes** (plain √ of next term, not a template); ALPHA No |
| log | 10^x | BIN (Base-N) | SHIFT **Yes**; ALPHA No |
| ln | e^x | OCT (Base-N) | SHIFT **Yes**; ALPHA No |
| (−) | log | **A** | Both **Yes** |
| °′″ | FACT | **B** | SHIFT No; ALPHA **Yes** (variable B) |
| x⁻¹ | x! | **C** | SHIFT No; ALPHA **Yes** (variable C) |
| sin | sin⁻¹ (asin) | **D** | Both **Yes** (asin, degrees) |
| cos | cos⁻¹ (acos) | **E** | Both **Yes** (acos, degrees) |
| tan | tan⁻¹ (atan) | **F** | Both **Yes** (atan, degrees) |
| STO | **RECALL (mini variable view)** | — | **Yes** |
| ENG | (Complex) | (Complex) | No |
| `(` | Abs | **x** | SHIFT No; ALPHA **Yes** (variable x) |
| `)` | prime | **y** | SHIFT No; ALPHA **Yes** (variable y) |
| S<=>D | mixed/improper fraction | **Z** | SHIFT No; ALPHA **Yes** (variable Z) |
| M+ | M− | **M** | SHIFT No; ALPHA **Yes** (variable M) |
| 7 / 8 / 9 | CONST / CONV / RESET | — | No |
| DEL | INS | UNDO | No (DEL is backspace in the app) |
| AC | OFF (handled by the runtime) | — | No (AC clears the app state) |
| × | nPr | GCD | No |
| ÷ | nCr | LCM | No |
| + | Pol | Int | No |
| − | Rec | Intg | No |
| 0 | Rnd | — | No |
| . | Ran# | RanInt | No |
| ×10^x | π | e | No |
| Ans | % | **PreAns** | SHIFT No; ALPHA **Yes** (variable PreAns) |
| EXE (`=`) | ≈ | — | No (EXE evaluates in the app) |
| MENU | SETUP (runtime) | — | No |

D-pad keys have no secondary legends.

### The subset the task called out

| Requirement | Legend | Status |
|---|---|---|
| CALC SHIFT / ALPHA | SOLVE / `=` | SOLVE known, not implemented; `=` implemented |
| SHIFT+sin/cos/tan | asin / acos / atan | **Implemented** (results in degrees) |
| ALPHA variables A–F | on (−), °′″, x⁻¹, sin, cos, tan | **Implemented** |
| ALPHA x / y | on `(` / `)` | **Implemented** |
| ALPHA M | on M+ | **Implemented** |
| ALPHA Z | on S<=>D | **Implemented** |
| ALPHA PreAns | on Ans | **Implemented** |
| SHIFT+STO | RECALL | **Implemented** (variable view) |
| SHIFT+√ | ³√ | **Implemented** |
| SHIFT+x² | x³ | **Implemented** |
| SHIFT+log | 10^x | **Implemented** |
| SHIFT+ln | e^x | **Implemented** |
| SHIFT+(−) | log | **Implemented** |
| SHIFT+x⁻¹ | x! | Known, **not implemented** (falls through to x⁻¹) |

## 4. What this app implements

* **Base operations:** digits, `.`, `+ − × ÷`, `x^`, `√`, `x²`, `log`, `ln`,
  `x⁻¹`, `sin`, `cos`, `tan`, unary minus via `(−)`, Ans. EXE evaluates and
  commits to Ans; DEL backspaces; AC clears the token stream, result and error.
  On entry the shortcut key that launched the app is still held, so the first
  key event is swallowed by `startup_guard`.
* **STO:** STO followed by a variable key inserts a `>` token then that
  variable, e.g. `9 STO A` renders `9>A`. The arrow is the single ASCII
  character `>` (glyph 62 of the native CW font), stored as one byte
  (`T_STO = 128`) and printed as one visible character — never `->`.
  EXE evaluates the stored expression and writes the variable.
* **ALPHA variables:** A=(−), B=°′″, C=x⁻¹, D=sin, E=cos, F=tan, x=`(`,
  y=`)`, Z=S<=>D, M=M+, PreAns=Ans. `ALPHA+CALC` inserts a visible `=`
  token (a no-op in evaluation; EXE still commits).
* **SHIFT implemented:** SHIFT+STO = RECALL (the variable mini view);
  SHIFT+√ = cube root; SHIFT+x² = x³; SHIFT+x^ = √; SHIFT+log = 10^x;
  SHIFT+ln = e^x; SHIFT+(−) = log;
  SHIFT+sin/cos/tan = asin/acos/atan (inverse trig, results in degrees).
* **Known but not implemented:** every legend marked "No" in §3, notably
  SOLVE, x!, FACT, Abs, prime, M−, d/dx, nPr/nCr, Pol/Rec, π/e, Rnd/Ran#,
  INS/UNDO and all Base-N/Complex legends. Holding SHIFT or ALPHA with one of
  these keys either performs the base operation or does nothing.
* **Formatting module:** `math_fmt.cwiz` is now the single, non-obfuscated
  formatting module: two-decimal values (`fmt_fixed`, `fmt_value_draw`,
  `fmt_result_draw`), token-to-string expression rendering (`fmt_expr`),
  direct-to-LCD rendering (`fmt_expr_draw`) with the one-character `>` arrow,
  literal function/variable names, and the variable view (`fmt_vars_draw`).
  It is currently included but not yet called by `main.cwiz`: the integration
  agent will wire it in (replace the local `draw_expr`/`draw_vars`/Ans block
  and remove the duplicated `out_*`/`expr_render` helpers from
  `math_tokens.cwiz`) if/when required. See `../README.md` and
  `../../firmware-re/fx580/docs/mathapp.md` for the API and caveats.
* **Reserved RAM:** Ans `0xD16C..0xD175`, input/token stream
  `0xD180..0xD247`, variables `0xD31A..0xD391`, future algorithm data
  `0xD600..0xD6FF`.
