---
name: llimage
description: Work with images as .llmage text using the llmimg library. Use to "see" a photo as compact text, generate or edit a picture as a .llmage string, render it to PNG, validate or repair AI-generated .llmage output, or convert between images and .llmage. Universal for OpenCode, Claude, ChatGPT, Cursor, Gemini and other agents. Trigger with @llimage (formerly @llmage).
---

# llimage — give any AI eyes and hands for images

`.llmage` is a compact text image format: one line (or a readable multi-line
file) that describes a whole picture. The `llmimg` Python library converts:

| Direction | Function | Result |
| --- | --- | --- |
| photo → text | `llmimg.encode(...)` | a `.llmage` line an LLM can read |
| text → photo | `llmimg.decode(...)` | a PNG an LLM can generate |
| prompt | `llmimg.get_prompt(style)` | ready system prompt for any text LLM |

This file is plain Markdown, so it works in OpenCode and in any other AI
tool. For non-OpenCode models, paste the **Universal prompt** at the end (or
the output of `llmimg.get_prompt()`) and render the result locally.

## Install

```bash
pip install llmimg==0.1.3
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

1. Three sections separated by `|`: `S:WxH|P:...|D:...`.
2. **Put a comma between runs**: `4a,4b` ✔ — `4a4b` ✘.
3. Rows are separated by `/`; there must be exactly **H** rows; the counts in
   every row must sum to **W**.
4. Palette letters are a single `a-z` or `A-Z`; use only defined letters.
5. Optional modifier: `*` = texture/noise (grass, leaves, bark, clouds);
   `~` = smooth gradient (sky, water, shadows).
6. Always render and inspect the PNG — never trust the text blindly.

## Format specification

```
S:<W>x<H> | P:<letter>=#rrggbb,... | D:<row>/<row>/.../<row>
```

| Section | Example | Meaning |
| --- | --- | --- |
| **S** — size | `S:64x64` | base grid; `1 ≤ W,H ≤ 4096`; spaces around `x` allowed |
| **P** — palette | `P:a=#87ceeb,b=#2d5a27` | `letter=#hex` pairs; `#rrggbb` or `#rgb`; up to 52 letters; 8–16 is usually enough |
| **D** — data | `16a/8a,8b/16b` | rows top→bottom; runs `<count><letter>[*~]` joined by commas |

A run is `<count><letter>` plus at most one modifier: `14a` = 14 pixels of
colour `a`; `4c*` = textured; `8a~` = smoothed.

## Verified example — 16×16 tree

This exact line is tested and renders correctly:

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e
```

How to read it:

- `S:16x16` — 16×16 grid.
- `P:` — `a` sky `#87ceeb`, `b` dark leaves `#2d5a27`, `c` light leaves
  `#7cb342`, `d` trunk `#4a3520`, `e` grass `#4caf50`.
- Row 9 is `1a,6c,2b,6c,1a` = 1 sky + 6 light leaves + 2 dark leaves +
  6 light leaves + 1 sky = 16 pixels. It draws the dark patch in the crown.
- 16 rows, every row sums to 16; the last row `16e` is the grass strip.

## Verified example — 24×12 landscape

```
S:24x12|P:a=#a8d8f0,b=#cfe8f8,c=#f4d03f,d=#6b8e6b,e=#3f6a3f,f=#7a5230,g=#d2b48c|24a~/24a~/10a~,4c,10a~/8a~,1c,6c,1c,8a~/6b~,12d,6b~/4b~,16d,4b~/2b~,8e,4e,8e,2b~/1b~,22e,1b~/24f/6f,12g,6f/2f,6g,8g,6g,2f/24f
```

Sky uses `~` for smooth gradients, grass uses `*` in generated art, and the
path/trunk use flat runs.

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
`(64,64)` for detail, `(128,128)` for more.

### B. Draw a picture (text → PNG)

1. Pick a `32x32` or `64x64` grid and 8–16 palette colours.
2. Design the scene row by row; RLE-encode each row **with commas**.
3. Save the line to `gen.llmage` with the file-write tool.
4. Render:

```bash
python -X utf8 -c "import llmimg; llmimg.decode('gen.llmage', upscale=8, output_path='out.png', seed=7)"
```

5. View the PNG. If it is flat, check commas, row count and row sums.
6. For complex scenes, write a Python generator that fills a 2D grid and emits
   RLE (see `examples/generators/` in the repo).

### C. Edit a picture

1. Decode to PNG and edit it (image editor or PIL).
2. Re-encode: `llmimg.encode(edited_image, size=(64,64), colors=16)`.
3. Decode again and compare with the original.

## Fault tolerance (what the decoder repairs)

- Glued runs `4a4b` decode as separate runs (0.1.2+); reversed tokens `a4`
  are repaired to `4a` as a fallback. Commas are still recommended.
- Short rows are padded with the last pixel; long rows are trimmed.
- Missing rows are filled from the previous row's first pixel.
- Unknown letters become the palette colour nearest to mid-grey; junk
  characters are skipped.
- `~` regions get Gaussian smoothing; `*` regions get procedural noise.
  `seed=` makes `*` reproducible.
- `decode` accepts a string, bytes or a file path. Default
  `output_path="result.png"`; pass `None` to skip saving. Default `upscale=8`.

## API reference

| Function | Purpose |
| --- | --- |
| `llmimg.encode(image, size=(64,64), colors=16, save_to=None)` | image path or `PIL.Image` → `.llmage` string; `save_to` writes it to a file |
| `llmimg.decode(data, upscale=8, output_path="result.png", seed=None)` | `.llmage` string/bytes/path → `PIL.Image` |
| `llmimg.get_prompt(style="realistic")` | system prompt teaching the format; 17 styles |
| `llmimg.LlmageParseError` | invalid S/P section or unsupported size |
| `llmimg.__version__` | `0.1.3` |

## Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Flat colour / shapes missing | glued runs on llmimg ≤ 0.1.1 | upgrade to 0.1.3; add commas |
| Colours shifted or stretched | row counts ≠ W | make every row sum to W |
| Vertical stripe of one colour | fewer than H rows | add the missing rows |
| Unexpected colour patch | letter not defined in P | define it or fix the letter |
| `LlmageParseError: invalid SIZE section` | bad S | use `S:WxH` |
| `LlmageParseError: palette is empty` | bad P | add `letter=#hex` entries |
| `IndexError` in `encode(colors=N)` | llmimg ≤ 0.1.1 on flat images | upgrade to 0.1.3 |

## Pre-decode checklist

1. `S:WxH` present and within `1..4096`.
2. Every letter used in D is defined in P.
3. Exactly H rows, separated by `/`.
4. Every row sums exactly to W.
5. Commas (or spaces) between runs — no glued `4a4b`.
6. Render and verify: not flat, expected colours present.

## Universal prompt (paste into any AI)

```text
You are an expert at the .llmage text image format. To create an image,
output exactly one line and nothing else:

S:<W>x<H>|P:<letter>=#rrggbb,...|<row>/<row>/.../<row>

Rules:
- Use a 32x32 or 64x64 grid and 8-16 palette colours (letters a-z, A-Z).
- Rows are separated by "/". There must be exactly H rows.
- A run is <count><letter>[*|~]; separate runs with commas: 5a,6c,1a.
- The counts in every row must sum to W.
- * = texture (grass, leaves, bark); ~ = smooth gradient (sky, water).
- Only use letters defined in the palette.
- Design the scene row by row before writing.
```

For a richer prompt with verified examples, run:

```bash
python -X utf8 -c "import llmimg; print(llmimg.get_prompt('realistic'))"
```

## Version & history

`llmimg 0.1.3`. **0.1.2** fixed glued-run decoding, comma-safe `encode()` and
palette padding (`IndexError`); **0.1.3** adds the multi-line `img.llmage`
example and this universal `@llimage` skill (formerly `@llmage`).
