# .llmage format specification — version 1.1

This document is the reference for the `.llmage` text image format implemented
by `llmimg 0.2.0`. It covers the canonical syntax, the meaning of every
construct, the tolerant parser used by `decode()` and the strict mode used by
`validate()` and `decode(..., strict=True)`.

## 1. Overview

A `.llmage` document is UTF-8 text describing a raster image as a palette plus
a run-length-encoded grid. Format **1.1** is backward compatible with 1.0 and
adds material textures, transparency, animation frames and macros.

A canonical single-frame document has three `|`-separated sections:

```
S:<width>x<height>|P:<letter>=<hex>,...|<rows>
```

- **S** — base grid size in cells.
- **P** — palette mapping single letters to colours.
- **D** — data: rows of runs, separated by `/`; frames by `;`.
- **R** — optional macro definitions (`|R:name=runs;...`) after the data.

Whitespace and newlines between tokens are ignored, so a document may be
formatted over several lines (see `img.llmage` in the repository).

## 2. Canonical grammar (EBNF)

```ebnf
document    = "S:" size "|" palette "|" frames [ "|" macros ] ;
size        = uint "x" uint ;                  (* 1 <= W,H <= 4096 *)
palette     = "P:" entry { "," entry } ;
entry       = letter "=" color ;
letter      = "a".."z" | "A".."Z" ;
color       = "#" ( 3 hex | 6 hex | 8 hex ) ;
frames      = frame { ";" frame } ;
frame       = row { "/" row } ;                (* exactly H rows *)
row         = element { "," element } ;        (* widths sum to W *)
element     = run | macro-ref ;
run         = uint letter [ mods ] ;
mods        = [ texture ] [ "~" ] ;
texture     = "*" [ material ] ;
material    = "g" | "f" | "w" | "b" | "s" ;
macro-ref   = [ uint ] "@" name ;
macros      = "R:" macro-def { ";" macro-def } ;
macro-def   = name "=" macro-body ;
macro-body  = element { "," element } ;
name        = ( letter | "_" ) { letter | digit | "_" } ;
uint        = digit { digit } ;                (* counts must be > 0 *)
hex         = digit | "a".."f" | "A".."F" ;
digit       = "0".."9" ;
```

Constraints:

- Every palette letter is defined once; at most 52 ASCII letters.
- A frame has exactly `H` rows (separated by `/`) and every row has runs whose
  counts sum to exactly `W`. Macro references count as their expanded width.
- A frame without macros has at least one run in every row.
- The macro section is optional; when present it appears after `P:` (canonical
  placement is at the end, after the data). A macro body is a run sequence
  without `/`.
- Counts are positive integers. There is no upper bound in the grammar, but
  `validate()` and `decode()` cap effective counts to the row width; base grid
  dimensions are limited to 4096×4096 (`MAX_GRID`).

## 3. Sections and semantics

### 3.1 Size — `S:<W>x<H>`

The base grid in cells. `S` must be uppercase and the separator is a lowercase
`x`; spaces around `x` are tolerated by the parser. After scaling by
`upscale` the output image is `(W * upscale) × (H * upscale)` pixels. `S` is
not the output size: `S:64x64` with `upscale=8` renders 512×512.

### 3.2 Palette — `P:<letter>=<color>,...`

| Colour form | Example | Meaning |
| --- | --- | --- |
| `#rgb` | `#f80` | shorthand, expands to `#ff8800`, opaque (`ff`) |
| `#rrggbb` | `#ff8800` | opaque colour, alpha `ff` |
| `#rrggbbaa` | `#ff880080` | RGBA colour, alpha `00` transparent … `ff` opaque |

Hex digits are case-insensitive. If any palette colour has alpha `< 255`, the
decoded image is RGBA (RGB otherwise). Alpha is rendered on its own channel
and is blurred in `~` regions just like colour. `#rgb` and opaque
`#rrggbbff` entries are valid but trigger validator warnings; `normalize()`
emits canonical lowercase `#rrggbb` or `#rrggbbaa` (8 digits only when
alpha < 255). Duplicate letters are validation errors (the tolerant parser
keeps the last definition).

### 3.3 Runs and modifiers

A run `<count><letter><mods>` paints `count` cells with the palette colour of
`letter` and optional rendering modifiers:

| Modifier | Name | Effect |
| --- | --- | --- |
| *(none)* | flat | bicubic-upscaled palette colour |
| `*` | generic texture | procedural fractal noise + grain (legacy 1.0 look) |
| `*g` | grass | material texture (green blades / tufts) |
| `*f` | foliage | material texture (leaf clusters) |
| `*w` | water | material texture (ripples / highlights) |
| `*b` | brick | material texture (mortar / brick pattern) |
| `*s` | sky | material texture (soft clouds / haze) |
| `~` | smooth | Gaussian blur of the base/alpha inside the region |

Modifiers combine: `*~` is generic texture plus smoothing; `*g~` is grass
plus smoothing. The canonical order is texture/material first, then `~`
(`6c*g~`). The validator accepts `~*g` too but `normalize()` rewrites it.
Repeated `*`, repeated `~`, generic `*` mixed with a material, or conflicting
materials (`*g*f`) are validation errors.

Rendering is deterministic for a given `seed`. Documents without any material
modifier use the exact 1.0 path (`*` only); documents with materials apply the
matching material texture per material letter and generic `*` only to runs
without a material, in sorted material order. `~` regions blur the base image
first (sigma `max(1.0, upscale * 0.2)`); textures are then added.

### 3.4 Frames — `;`

`;` separates animation frames. Every frame repeats the full `H × W` grid
using the shared palette and macros. There is no per-frame palette or delay in
the format; delays, looping and container formats are decoder arguments
(`decode_animation(..., duration=100, loop=0)`). `decode(..., frame=N)` selects
one frame: `0` is the first, negative indices count from the end, an
out-of-range index raises `ValueError`. A document without `;` has one frame.

### 3.5 Macros — `R:name=runs;...`

The trailing macro section defines named run sequences, e.g.
`|R:wall=2b,12a,2b;roof=4c,8c,4c`. A reference `@name` expands to the body
once; `N@name` expands to the body `N` times (`N > 0`). Macros may reference
other macros (forward references allowed); cycles, unknown names, empty
bodies, duplicate names and zero counts are validation errors. Unused macros
are warnings. `normalize()` expands macros and removes the `R:` section.
Macro names match `[A-Za-z_][A-Za-z0-9_]*`. Bodies are expanded depth-first
with a recursion guard in the tolerant decoder.

## 4. Tolerant parsing, validation and strict mode

`validate()` checks the document against this specification and returns a
`ValidationReport` (`ok`, `width`, `height`, `colors`, `rows`, `runs`,
`chars`, `frames`, `macros`, `materials`, `has_alpha`, `errors`, `warnings`).
`ok` is true exactly when `errors` is empty; warnings do not make a document
invalid. `decode()` is tolerant by default and repairs the issues below;
`decode(..., strict=True)` (and `llmimg decode --strict`) first runs
`validate()` and raises `LlmageParseError` if `ok` is false. `normalize()`
applies the same repairs as the tolerant decoder and emits a canonical
one-line document.

| Input issue | `validate()` | Tolerant `decode()` / `normalize()` |
| --- | --- | --- |
| glued runs `4a4b` | error: missing comma | parsed as two runs (normal runs matched first) |
| reversed token `a4` | error: reversed run | repaired to `4a` |
| unknown palette letter `4z` | error: undefined letter | nearest palette RGB to mid-grey |
| row width ≠ W | error: width mismatch | trimmed / padded with the last pixel (or previous row's first pixel for an empty row) |
| wrong number of rows | error: expected H rows | missing rows filled; extra rows ignored |
| unknown macro `@x` | error: undefined macro | expands to nothing |
| zero count `0a` | error: zero count | treated as 1 |
| trailing/empty comma | error | ignored |
| junk characters | error: unexpected character | skipped |
| `#rgb` / `#rrggbbff` | warning | decoded normally, normalized to canonical hex |
| unused palette letters / macros | warning | unused letters dropped by `normalize()`; macros expanded |
| missing `P:` prefix | warning | accepted |
| missing/invalid S or empty palette | error | raises `LlmageParseError` |

Additional tolerant syntax: optional `D:` before the first frame, `P:` and `D:`
prefixes are case-insensitive, additional `R:` sections are merged, and
whitespace can separate tokens where the canonical grammar requires commas.
The canonical output of `normalize()` always follows section 2.

## 5. Token cost

Approximate cost of canonical constructs. Token counts are estimates
(`characters / 4`, as used by `llmimg info` and the playground); real LLM
tokenizers vary.

| Construct | Example | Chars | ≈ Tokens |
| --- | --- | ---: | ---: |
| size + palette header | `S:64x64\|P:` | 10 | 2.5 |
| palette entry, 6-digit | `a=#87ceeb,` | 10 | 2.5 |
| palette entry, alpha | `a=#87ceeb80,` | 12 | 3.0 |
| palette entry, 3-digit | `a=#f00,` | 7 | 1.75 |
| flat run | `16a,` | 4 | 1.0 |
| textured / smooth run | `16a*,` / `16a~,` | 5 | 1.25 |
| material run | `16a*g,` | 6 | 1.5 |
| material + smooth run | `16a*g~,` | 7 | 1.75 |
| macro call | `@wall,` / `2@wall,` | 6 / 7 | 1.5 / 1.75 |
| macro definition | `\|R:wall=2b,12a,2b` | 17 | 4.25 |
| row / frame / section separator | `/` `;` `,` `\|` | 1 | 0.25 |

Reference document sizes:

| Document | Grid | Chars | ≈ Tokens |
| --- | --- | ---: | ---: |
| Tree (`TREE_EXAMPLE`) | 16×16 | 200 | 50 |
| Landscape (`LANDSCAPE_EXAMPLE`) | 24×12 | 189 | 47 |
| Materials demo | 24×14 | 133 | 33 |
| Macros demo | 16×6 | 105 | 26 |
| Alpha demo | 8×8 | 113 | 28 |
| Animation demo (3 frames) | 8×6 | 109 | 27 |

Cost-saving rules: use long runs, merge adjacent equal runs, keep 8–16 palette
colours, prefer `#rrggbb` (6 digits) unless transparency is needed, place
repeated substructures in `R:` macros only when they appear often enough to
pay for the definition, and use `encode(..., max_chars=N)` to fit a budget by
shrinking the grid and palette automatically. For a quality/size comparison
against JPEG and WebP at equal budgets, run `benchmarks/benchmark.py`.

## 6. Worked examples

Tree — 16×16, 5 colours (all rows sum to 16, 16 rows):

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e
```

Macros — one wall pattern reused six times, then a roof (total 6 rows):

```
S:16x6|P:a=#f4d03f,b=#2c3e50,c=#e74c3c|@wall/@wall/@wall/@wall/@wall/@roof|R:wall=2b,12a,2b;roof=4c,8c,4c
```

Transparency — RGBA output (transparent border, translucent white, red):

```
S:8x8|P:a=#00000000,b=#4caf50,c=#ffffff80,d=#ff6b6bcc|2a,4c,2a/8a/8a/1a,6b,1a/1a,2d,2b,2d,1a/1a,6b,1a/8a/2a,4c,2a
```

Animation — three 8×6 frames separated by `;`:

```
S:8x6|P:a=#87ceeb,b=#ffcc00,c=#4caf50|8a/8a/8a/2a,4b,2a/8a/8c;8a/8a/2a,4b,2a/8a/8a/8c;8a/2a,4b,2a/8a/8a/8a/8c
```

Materials — sky, water, brick and grass with `*s *w *b *g`:

```
S:24x14|P:a=#87ceeb,b=#1e88e5,c=#b5533c,d=#4caf50|24a*s/24a*s/24a*s/24a*s/24a*s/24b*w/24b*w/24b*w/24c*b/24c*b/24c*b/24d*g/24d*g/24d*g
```

## 7. Conformance and tests

- `tests/test_validate_cli.py` — validator/normalizer cases and CLI.
- `tests/test_format11.py` — materials, alpha, frames, macros, parsing.
- `tests/test_animation_cli.py` — `encode_animation` / `decode_animation`.
- `tests/test_fuzz.py` — deterministic fuzzing, normalize round-trips and
  `decode(strict=True)` / `--strict`.
- `llmimg.prompts.FORMAT_RULES` — the condensed prompt version for LLMs.

A decoder is conformant with 1.1 if it renders all canonical examples above,
returns RGBA when any alpha < 255, treats `;` frames and `@`/`N@` macros as
specified, and produces identical pixels for `decode(text, seed=S)` and
`decode(normalize(text), seed=S)` (up to RGBA mode when unused alpha letters
are dropped).
