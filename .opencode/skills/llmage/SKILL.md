---
name: llmage
description: Work with images as .llmage text using the llmimg library. Use to "see" a photo as compact text, generate a picture as a .llmage string and render it to PNG, or convert between images and the .llmage format. Trigger with @llmage.
---

# llmage — images as one line of text

`.llmage` is a text image format. Any picture becomes ONE ASCII line:
grid size + color palette + run-length-encoded rows. The `llmimg` Python
library converts photo → text (`encode`) and text → PNG (`decode`).

## Golden rules (read these first)

1. One line, three sections separated by `|`: `S:WxH|P:a=#rrggbb,...|D:rows`
2. **Put a COMMA between runs in every row**: `4a,4b` ✔ — `4a4b` ✘ (see §3).
3. Rows are separated by `/`. There must be exactly **H rows**. The counts in
   every row must sum to **W**.
4. Palette: one letter = one hex color, up to 32 colors. Use ONLY letters
   defined in the palette.
5. Optional modifier after a run letter: `*` = texture/noise, `~` = smooth
   gradient.

## 1. Format specification

```
S:<W>x<H>|P:<letter>=#rrggbb,<letter>=#rrggbb,...|<run>,<run>,.../<run>,.../.../<run>,...
```

| Section | Example | Meaning | Rules |
| --- | --- | --- | --- |
| **S** — Size | `S:64x64` | Grid width × height in pixels | Required. `1 ≤ W,H ≤ 4096`. Spaces around `x` allowed. |
| **P** — Palette | `P:a=#8ecae6,b=#ffffff` | Letter → color dictionary | Comma-separated `letter=#hex`; hex `#rrggbb` or `#rgb`. Letters are single `a–z` or `A–Z` (case-sensitive). Keep 8–16 colors for drawings, 32 max. Invalid entries are ignored; an empty palette is an error. |
| **D** — Data | `14a,15d,6f,.../...` | Pixels, top row to bottom row | Rows joined by `/` (exactly H rows). Row = runs joined by `,`. Run = `<count><letter>` + optional modifier. |

**A run** is `<count><letter>[*|~]`:

- `<count>` — how many consecutive pixels, e.g. `14a` = 14 pixels of color `a`.
- `*` — procedural texture / noise (foliage, grass, bark, clouds): `4c*`.
- `~` — smooth gradient / soft blur (sky, water, shadows, fog): `8a~`.
- One modifier per run, at most. Sum of counts in a row = W.

## 2. Verified example — 16×16 tree

This exact line is tested and renders correctly:

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e
```

How to read it:

- `S:16x16` — 16×16 grid.
- `P:` — `a` sky `#87ceeb`, `b` dark leaves `#2d5a27`, `c` light leaves
  `#7cb342`, `d` trunk `#4a3520`, `e` grass `#4caf50`.
- Row 9 is `1a,6c,2b,6c,1a` = 1 sky + 6 light leaves + 2 dark leaves +
  6 light leaves + 1 sky = 16 pixels. It draws the dark patch in the center of
  the crown.
- Total rows: 16, each row sums to 16. Last row `16e` = grass strip.

```
16a
16a
16a
5a,6c,5a
4a,8c,4a
3a,10c,3a
2a,12c,2a
1a,14c,1a
1a,6c,2b,6c,1a
1a,6c,2b,6c,1a
1a,14c,1a
2a,12c,2a
4a,8c,4a
7a,2d,7a
7a,2d,7a
16e
```

(Shown vertically for readability — in the actual `.llmage` line the rows
are joined by `/` with no newlines.)

## 3. ⚠️ The #1 trap: runs must be separated

**Always write a comma (or a space) between runs**: `5a,6c`, never `5a6c`.

Why: the decoder tolerates reversed tokens like `a4` (= `4a`) as a fallback.
Older versions (≤ 0.1.1) applied that repair to the whole row up-front, which
mangled glued runs (`5a6c` → `a6` → `6a`) and collapsed the row into one flat
colour. Since **0.1.2** the decoder scans left-to-right and matches normal
runs first, so glued runs decode correctly and reversed tokens are only
repaired as a fallback. Commas still keep text unambiguous for every decoder
version and for human readers. Never write `4a4b`, `16a8b`, etc.

## 4. How the decoder behaves (exact tolerance rules)

- Sections are split by `|`. `S:` must match `S:WxH`, `P:` must contain at
  least one valid `letter=#hex` entry — otherwise `LlmageParseError`.
  The `P:` prefix itself is optional; the `S:` prefix is required.
- **Glued runs** (`4a4b`) decode as separate runs (fixed in 0.1.2) and
  **reversed tokens** (`a4`) are repaired as a fallback. Commas are optional
  for the parser but recommended.
- **Fewer rows than H**: missing rows are filled with the first pixel of the
  previous row (a vertical stripe).
- **Row wider than W**: trimmed. **Row narrower than W**: padded with the
  last pixel of that row.
- **Unknown letter in D**: replaced by the palette color nearest to mid-grey.
- Junk / unrecognized characters in D are silently skipped.
- `~` regions are blended with a Gaussian blur; `*` regions get procedural
  noise + grain (stronger in bright areas). Pass `seed=` to `decode` for
  reproducible renders.
- Base grid is upscaled bicubically by `upscale` (default 8×: 64×64 → 512×512).
- `decode` accepts a string, bytes, or a path to a `.llmage` file.
  Default `output_path="result.png"`; pass `output_path=None` to skip saving.

## 5. Commands (shell)

Use `python -X utf8 -c "..."` so non-ASCII output prints on Windows; use
forward slashes in paths; double quotes outside, single quotes inside. If
`python` is missing, try `py -3`.

**Photo → .llmage (so you can "see" an image as text):**

```bash
python -X utf8 -c "import llmimg; print(llmimg.encode('photo.jpg', size=(64,64), colors=16))"
```

**Render a .llmage file to PNG:**

```bash
python -X utf8 -c "import llmimg; llmimg.decode('gen.llmage', upscale=8, output_path='out.png')"
```

**Render an inline string:**

```bash
python -X utf8 -c "import llmimg; llmimg.decode('S:16x16|P:...|16a/...', upscale=8, output_path='out.png')"
```

**Built-in system prompt (format rules + examples for any LLM, 17 styles):**

```bash
python -X utf8 -c "import llmimg; print(llmimg.get_prompt('realistic'))"
```

**If printing fails**, write to a file instead:

```bash
python -X utf8 -c "import llmimg; open('prompt.txt','w',encoding='utf-8').write(llmimg.get_prompt('realistic'))"
```

## 6. Workflows

### A. "See" a photo (image → text)
1. Run `llmimg.encode('photo.jpg', size=(64,64), colors=16)`.
2. Reason about the returned text: palette gives the main colors, rows and
   run counts give the layout (large runs = big flat areas, many short runs =
   detail). Use `size=(32,32)` for a quick look, `(64,64)` for more detail.
3. You can read/summarize the encoded text even though its runs are glued
   (that only matters for rendering — see §7).

### B. Draw a picture (text → PNG)
1. Pick a grid (32×32 or 64×64) and a small palette (8–16 colors).
2. Design the scene row by row, then RLE-encode each row **with commas**.
3. Save the line to `gen.llmage` with the file-write tool.
4. Render with the decode command above.
5. **Verify the result**: view the PNG and/or count colors in it. If the
   output is a single flat color, you forgot commas or got the row order wrong.
   For complex scenes, write a small Python script that fills a 2D grid and
   emits RLE with joins — easier than hand-writing hundreds of runs.

## 7. History: `encode()` comma bug (fixed in 0.1.2)

In `llmimg ≤ 0.1.1`, `encode()` joined runs **without commas** and the decoder
could then corrupt those rows, so a direct `encode → decode` round trip could
lose content (e.g. a green square disappeared and the render turned solid
sky). Since **0.1.2** `encode()` emits comma-separated runs and the decoder
parses glued runs correctly. Only if you must support older versions, insert
commas into section D before decoding:

```python
import re, llmimg
s = llmimg.encode("photo.jpg", size=(64, 64), colors=16)
S, P, D = s.split("|", 2)
D = re.sub(r"([a-zA-Z][*~]?)(?=\d)", r"\1,", D)   # comma before every count
s = f"{S}|{P}|{D}"
llmimg.decode(s, upscale=8, output_path="out.png")
```

Note: `encode()` resizes with LANCZOS, quantizes with median-cut (no
dithering), keeps only colors that actually occur, assigns palette letters
starting from `a`, classifies texture (`*`) / gradient (`~`) areas and
RLE-compresses them. Its default `size=(64,64)`, `colors=16` (1..52 allowed).

## 8. API reference

| Function | Purpose |
| --- | --- |
| `llmimg.encode(image_path, size=(64,64), colors=16, save_to=None)` | Image (path or PIL.Image) → `.llmage` string. `save_to` writes the text to a file. |
| `llmimg.decode(llmage_data, upscale=8, output_path='result.png', seed=None)` | `.llmage` string / bytes / file path → `PIL.Image`, saved to `output_path` unless `None`. `seed` makes `*` noise reproducible. |
| `llmimg.get_prompt(style='realistic')` | Ready system prompt teaching the format (17 styles). |
| `llmimg.LlmageParseError` | Exception raised for invalid S/P sections or unsupported sizes. |
| `llmimg.__version__` | Library version (`0.1.2`). |

## 9. Pre-decode checklist

1. One line: `S|P|D`, sections split by `|`.
2. `S:WxH` present, `1 ≤ W,H ≤ 4096`.
3. Every letter used in D is defined in P.
4. Exactly H rows, joined by `/`.
5. Counts in every row sum exactly to W.
6. **Commas (or spaces) between runs** — no glued `4a4b`.
7. After rendering: picture not a solid color; expected colors are present.

## 10. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| Render is one flat color / shapes missing | Glued runs (`4a4b`) on llmimg ≤ 0.1.1 | Upgrade to 0.1.2 or add commas: `4a,4b` |
| Row colors shifted or stretched | Counts in a row ≠ W | Make the row sum to W |
| Vertical stripe of one color | Fewer than H rows | Add the missing rows |
| Unexpected color patch | Letter not defined in P | Define it or fix the letter |
| `LlmageParseError: invalid SIZE section` | Bad `S` section | Use `S:WxH`, e.g. `S:64x64` |
| `LlmageParseError: palette is empty` | No valid `x=#hex` in P | Fix palette entries |
| Encode→decode lost content | `encode()` bug on llmimg ≤ 0.1.1 | Upgrade to 0.1.2 (or re-insert commas in D) |
| `IndexError` in `encode(colors=N)` on flat images | Palette shorter than N on llmimg ≤ 0.1.1 | Upgrade to 0.1.2 |
