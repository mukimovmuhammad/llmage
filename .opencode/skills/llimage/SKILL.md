---
name: llimage
description: Work with images as .llmage text using the llmimg library. Use to "see" a photo as compact text, generate or edit a picture as a .llmage string, render it to PNG/RGBA/GIF, validate or repair AI-generated .llmage output, or convert between images and .llmage. Supports format 1.1 (textures/materials, alpha, animation, macros). Universal for OpenCode, Claude, ChatGPT, Cursor, Gemini and other agents. Trigger with @llimage (formerly @llmage).
---

# llimage — give any AI eyes and hands for images

`.llmage` is a compact text image format: one line (or a readable multi-line
file) that describes a whole picture. The `llmimg` Python library converts:

| Direction | Function | Result |
| --- | --- | --- |
| photo → text | `llmimg.encode(...)` | a `.llmage` line an LLM can read |
| text → photo | `llmimg.decode(...)` | a PNG (or RGBA) an LLM can generate |
| validate / repair | `llmimg.validate(...)` / `llmimg.normalize(...)` | report / canonical `.llmage` |
| prompt | `llmimg.get_prompt(style)` | ready system prompt for any text LLM |

This file is plain Markdown, so it works in OpenCode and in any other AI
tool. For non-OpenCode models, paste the **Universal prompt** at the end (or
the output of `llmimg.get_prompt()`) and render the result locally.

## Install

```bash
pip install llmimg==0.2.0
```

For **all OpenCode projects**, copy the skill to the global config:

```bash
# Linux / macOS
mkdir -p ~/.config/opencode/skills
cp -r .opencode/skills/llimage ~/.config/opencode/skills/
```

```powershell
# Windows PowerShell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\opencode\skills" | Out-Null
Copy-Item -Recurse .opencode\skills\llimage "$env:USERPROFILE\.config\opencode\skills\"
```

OpenCode also discovers `~/.claude/skills` and `.claude/skills`, so the same
`SKILL.md` can be shared with Claude-style agents.

## Golden rules

1. Three sections separated by `|`: `S:WxH|P:...|D:...` (optional `|R:...`
   macro section after the data).
2. **Put a comma between runs**: `4a,4b` ✔ — `4a4b` ✘.
3. Rows are separated by `/`; there must be exactly **H** rows; the counts in
   every row must sum to **W**.
4. Palette letters are a single `a-z` or `A-Z`; use only defined letters.
5. Modifiers: `*` = generic texture; `~` = smooth gradient; `*g *f *w *b *s`
   = grass / foliage / water / brick / sky materials (combinable with `~`).
6. Always render and inspect the result — or call `llmimg.validate(text)`
   first. Never trust LLM text blindly.

## Format specification (1.1)

```
S:<W>x<H>|P:<letter>=#rrggbb,...|D:<row>/<row>/.../<row>[|R:name=runs;...]
```

| Section | Example | Meaning |
| --- | --- | --- |
| **S** — size | `S:64x64` | base grid; `1 ≤ W,H ≤ 4096`; lowercase `x` |
| **P** — palette | `P:a=#87ceeb,b=#2d5a27` | `letter=#hex`: `#rgb`, `#rrggbb` or `#rrggbbaa` (alpha); up to 52 letters |
| **D** — data | `16a/8a,8b/16b` | rows top→bottom; runs `<count><letter><mods>` joined by commas |
| **R** — macros | `R:wall=2b,12a,2b` | optional; `wall` is used as `@wall` or `2@wall` inside rows |

A run is `<count><letter>` plus an optional modifier:

| Modifier | Effect |
| --- | --- |
| none | flat colour |
| `*` | procedural texture (foliage, bark, grass, clouds) |
| `*g` `*f` `*w` `*b` `*s` | material textures: grass, foliage, water, brick, sky |
| `~` | smooth gradient / Gaussian softening (sky, water, shadows) |
| `*~`, `*g~` | combined (canonical order: texture/material first, then `~`) |

**Format 1.1 extras:** alpha `#rrggbbaa` makes `decode` return RGBA; frames
are separated by `;` in DATA (each frame has all H rows); macros define
reusable run sequences in `R:`.

## Verified example — 16×16 tree

This exact line is tested and renders correctly:

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e
```

How to read it: `S:16x16` is a 16×16 grid; `a` sky, `b` dark leaves, `c` light
leaves, `d` trunk, `e` grass. Row 9 is `1a,6c,2b,6c,1a` = 1 sky + 6 light
leaves + 2 dark leaves + 6 light leaves + 1 sky = 16 pixels. All 16 rows sum
to 16; `16e` is the grass strip.

## Verified example — 24×12 landscape

```
S:24x12|P:a=#a8d8f0,b=#cfe8f8,c=#f4d03f,d=#6b8e6b,e=#3f6a3f,f=#7a5230,g=#d2b48c|24a~/24a~/10a~,4c,10a~/8a~,8c,8a~/6b~,12d,6b~/4b~,16d,4b~/2b~,20e,2b~/1b~,22e,1b~/24f/6f,12g,6f/2f,20g,2f/24f
```

Sky uses `~` for smooth gradients, grass uses `*` in generated art, and the
path/trunk use flat runs.

## Format 1.1 — materials, alpha, animation, macros

Materials (sky `*s`, water `*w`, brick `*b`, grass `*g`):

```
S:24x14|P:a=#87ceeb,b=#1e88e5,c=#b5533c,d=#4caf50|24a*s/24a*s/24a*s/24a*s/24a*s/24b*w/24b*w/24b*w/24c*b/24c*b/24c*b/24d*g/24d*g/24d*g
```

- Transparency: `P:a=#00000000,b=#4caf50,c=#ffffff80` — `00` invisible, `ff`
  opaque; decoded result is RGBA.
- Animation: `...|row1/row2;row1/row2;...` — every `;` starts a new frame
  with all H rows. Render one with `decode(..., frame=N)` or all with
  `decode_animation(...)` (GIF / APNG / WebP).
- Macros: define once, use often — `@wall` = one copy, `3@wall` = three copies:

```
S:16x6|P:a=#f4d03f,b=#2c3e50,c=#e74c3c|@wall/@wall/@wall/@wall/@wall/@roof|R:wall=2b,12a,2b;roof=4c,8c,4c
```

## Multi-line files (human-readable)

Whitespace and newlines between sections, palette entries and runs are
ignored. A `.llmage` file can therefore be formatted for humans:

```
S:512x512
| P:
    a=#fec578, b=#ec8760, c=#df7b5c, d=#dc775a,
    e=#cc765d, f=#d36762, ...
| D:
    467N, 1a*, 44N /
    512N /
    512N /
    ...
```

`S` is the **base grid**, not the output PNG size. `S:512x512` with
`upscale=1` gives a 512×512 PNG; the usual `S:64x64` with `upscale=8` gives
the same 512×512 PNG with ~10× less text — better for LLM prompts. A complete
example lives in the repo: `img.llmage` → `img.png`.

## Workflows

### A. "See" a photo (image → text)

```bash
python -X utf8 -c "import llmimg; print(llmimg.encode('photo.jpg', size=(64,64), colors=16))"
```

Read the palette (main colours) and the runs (layout): large runs are flat
areas, many short runs are detail. Use `size=(32,32)` for a quick look,
`(64,64)` for detail, `(128,128)` for more. Add `macros=True` for repetitive
images and `max_chars=2000` to fit an LLM prompt budget.

### B. Draw a picture (text → PNG)

1. Pick a `32x32` or `64x64` grid and 8–16 palette colours.
2. Design the scene row by row; RLE-encode each row **with commas**.
3. Save the line to `gen.llmage` with the file-write tool.
4. Validate and render (`strict=True` catches structural mistakes; default
   mode repairs them):

```bash
python -X utf8 -c "import llmimg; r=llmimg.validate('gen.llmage'); print(r.summary(), r.errors); llmimg.decode('gen.llmage', upscale=8, output_path='out.png', seed=7, strict=r.ok)"
```

5. View the PNG. If it is flat, check commas, row count and row sums.
6. For complex scenes, write a Python generator that fills a 2D grid and emits
   RLE (see `examples/generators/` in the repo).

### C. Repair a hallucinated `.llmage`

```bash
llmimg validate broken.llmage        # or --json; shows errors/warnings
llmimg normalize broken.llmage -o fixed.llmage   # repairs & canonicalizes
```

`normalize()` fixes glued/reversed runs, wrong widths, missing rows and
unknown letters, expands macros, merges identical runs and drops unused
palette entries.

### D. Edit a picture

1. Decode to PNG and edit it (image editor or PIL).
2. Re-encode: `llmimg.encode(edited_image, size=(64,64), colors=16)`.
3. Decode again and compare with `llmimg.compare(original, result)` (PSNR,
   SSIM, MSE, MAE).

## Fault tolerance (what the tolerant decoder repairs)

- Glued runs `4a4b` decode as separate runs; reversed tokens `a4` are repaired
  to `4a` as a fallback. Commas are still required by `validate()`.
- Short rows are padded with the last pixel; long rows are trimmed.
- Missing rows are filled from the previous row's first pixel; unknown letters
  become the palette colour nearest to mid-grey; junk characters are skipped.
- Unknown macros expand to nothing; zero counts act as 1.
- `~` regions get Gaussian smoothing; `*` regions get procedural noise;
  materials `*g *f *w *b *s` replace `*` with matching textures. `seed=` makes
  renders reproducible.
- `validate()` reports these issues; `decode(..., strict=True)` raises
  `LlmageParseError` instead of repairing. Warnings (3-digit hex, opaque
  8-digit alpha, unused letters/macros, missing `P:`) never make a document
  invalid.

## API reference (llmimg 0.2.0)

| Function | Purpose |
| --- | --- |
| `llmimg.encode(image, size=(64,64), colors=16, save_to=None, max_chars=None, dither="none", quantizer="mediancut", seed=0, macros=False)` | image path or `PIL.Image` → `.llmage` string |
| `llmimg.decode(data, upscale=8, output_path="result.png", seed=None, frame=0, strict=False)` | `.llmage` string/bytes/path → `PIL.Image` (RGB or RGBA) |
| `llmimg.encode_animation(frames_or_gif, size=(64,64), colors=16, ...)` | frames / GIF → animated `.llmage` (`;`-frames) |
| `llmimg.decode_animation(data, upscale=8, output_path=None, seed=None, duration=100, loop=0, strict=False)` | all frames; saves GIF / APNG / WebP |
| `llmimg.validate(data)` | `ValidationReport`: `ok`, stats, `errors`, `warnings` |
| `llmimg.normalize(data)` | canonical one-line `.llmage` |
| `llmimg.compare(a, b, resize=True)` | `QualityReport` with PSNR / SSIM / MSE / MAE |
| `llmimg.get_prompt(style="realistic")` | system prompt teaching the format; 17 styles |
| `llmimg.LlmageParseError` | invalid S/P section, unsupported size, or strict failure |
| `llmimg.__version__` | `0.2.0` |

## CLI, playground & MCP

```bash
llmimg encode photo.jpg -o photo.llmage --size 64x64 --colors 16 --macros
llmimg decode photo.llmage -o photo.png --upscale 8 --seed 7 --strict
llmimg encode-anim f1.png f2.png f3.png -o anim.llmage
llmimg decode anim.llmage --animation -o anim.gif    # or .png / .webp
llmimg validate photo.llmage --json
llmimg normalize broken.llmage -o fixed.llmage
llmimg web        # local browser playground: http://127.0.0.1:8000/
llmimg mcp        # stdio MCP server (also llmimg-mcp): encode/decode/validate/normalize/get_prompt
```

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Flat colour / shapes missing | glued runs or wrong widths | add commas; make every row sum to W |
| Colours shifted or stretched | row counts ≠ W | `llmimg validate` / `normalize()` |
| Vertical stripe of one colour | fewer than H rows | add the missing rows |
| Unexpected colour patch | letter not defined in P | define it or fix the letter |
| `LlmageParseError: invalid SIZE section` | bad S | use `S:WxH` with lowercase `x` |
| `LlmageParseError: palette is empty` | bad P | add `letter=#hex` entries |
| `LlmageParseError: invalid .llmage: ...` | `strict=True` and validation errors | follow the listed errors or use default tolerant mode |
| `frame N out of range` | wrong frame index | count frames (`;` + 1) |

## Pre-decode checklist

1. `S:WxH` present and within `1..4096` (lowercase `x`).
2. Every letter used in D is defined in P; every `@macro` is defined in R.
3. Exactly H rows per frame, frames separated by `;`.
4. Every row sums exactly to W (macro references count as expanded width).
5. Commas between runs; modifiers valid (`*`, `~`, `*g`, `*f`, `*w`, `*b`,
   `*s`, `*~`, `*g~`).
6. `llmimg.validate(text).ok` is true, then render and verify visual quality.

## Universal prompt (paste into any AI)

```text
You are an expert at the .llmage text image format (version 1.1). To create
an image, output exactly one line and nothing else:

S:<W>x<H>|P:<letter>=#rrggbb,...|<row>/<row>/.../<row>

Rules:
- Use a 32x32 or 64x64 grid and 8-16 palette colours (letters a-z, A-Z).
- Rows are separated by "/". There must be exactly H rows.
- A run is <count><letter><mods>; separate runs with commas: 5a,6c,1a.
- The counts in every row must sum to W.
- * = texture (grass, leaves, bark); ~ = smooth gradient (sky, water).
- Only use letters defined in the palette. Design the scene row by row before writing.

Optional format 1.1 features:
- Materials: *g grass, *f foliage, *w water, *b brick, *s sky; combine with ~
  as *g~. Example run: 6c*f~.
- Transparency: palette colour #rrggbbaa (00 transparent .. ff opaque).
- Animation: separate frames with ";" (each frame has all H rows).
- Macros: append |R:name=2b,12a,2b and use @name or 3@name inside rows.
```

For a richer prompt with verified examples, run:

```bash
python -X utf8 -c "import llmimg; print(llmimg.get_prompt('realistic'))"
```

## Version & history

`llmimg 0.2.0`. **0.1.2** fixed glued-run decoding, comma-safe `encode()` and
palette padding; **0.1.3** added the multi-line `img.llmage` example and this
universal `@llimage` skill; **0.2.0** adds `validate()`/`normalize()`, CLI,
`max_chars` budget, `compare()` quality metrics, dithering, k-means++, format
1.1 (materials, alpha, animation, macros), web playground, MCP server, VS Code
extension, `decode(strict=True)`, fuzz tests and `docs/FORMAT_SPEC.md`.
