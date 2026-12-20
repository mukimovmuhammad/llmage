# llmimg

Open-source Python library that converts images into a **super-compressed text
format** `.llmage` — and back. Any text-based LLM can then “see” a picture as
a short line of text and generate new detailed imagery using only text tokens.

```bash
pip install llmimg
```

[![CI](https://github.com/mukimovmuhammad/llmage/actions/workflows/ci.yml/badge.svg)](https://github.com/mukimovmuhammad/llmage/actions/workflows/ci.yml)
[![Publish](https://github.com/mukimovmuhammad/llmage/actions/workflows/publish.yml/badge.svg)](https://github.com/mukimovmuhammad/llmage/actions/workflows/publish.yml)

Requires Python 3.10+ and uses only **Pillow** + **NumPy**.

---

## Quick start

```python
import llmimg

# 1. Photo → text ("eyes" for an LLM)
data = llmimg.encode("photo.jpg", size=(64, 64), colors=16, save_to="photo.llmage")
print(data)

# 2. Text → photo ("hands" for an LLM)
img = llmimg.decode("photo.llmage", upscale=8, output_path="result.png")

# 3. Get a ready-made system prompt for any text LLM
prompt = llmimg.get_prompt(style="realistic")
```

## The .llmage format

A single line with three sections separated by `|`:

```
[РАЗМЕР] | [ПАЛИТРА] | [RLE-СЕТКА]
S:<w>x<h> | P:<a>=#rrggbb,... | <rows>
```

| Section | Example | Meaning |
| --- | --- | --- |
| `S` | `S:64x64` | base grid 64×64 = 4096 pixels |
| `P` | `P:a=#87ceeb,b=#2d5a27` | ≤ 32 colours bound to letters `a`–`z`, `A`–`Z` |
| `D` | `16a,6a,4b,6a/...` | rows RLE-compressed, separated by `/`; runs inside a row separated by `,` |

**RLE runs** — `<count><letter>[modifier]`:

- `16a` → 16 pixels of colour `a`
- `4b*` → 4 pixels of `b` **with procedural micro-texture** (foliage, bark, grass, clouds)
- `6a~` → 6 pixels of `a` **with smooth gradient / soft edges** (sky, water, shadows)

**Rules of thumb:**

- Separate runs with commas: `6a,4b*,10a` (never `6a4b*`). Every row must sum
  exactly to the grid width and there must be exactly `H` rows. Keep palettes
  small (8–16 colours) and reuse letters.

**Format 1.1 extensions** (optional, backward compatible):

- **Materials**: `*g` grass, `*f` foliage, `*w` water, `*b` brick, `*s` sky,
  combinable with `~` (`6c*f~`). **Transparency**: palette colours may be
  `#rrggbbaa`; decode returns RGBA when any alpha < 255.
- **Animation**: frames separated by `;`. **Macros**: trailing
  `|R:name=runs;...` defines snippets referenced as `@name` / `N@name`.

Example (tree, 16×16):

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/7a,2d,7a/7a,2d,7a/16e
```

## API

### `llmimg.encode(image_path, size=(64, 64), colors=16, save_to=None, max_chars=None, dither="none", quantizer="mediancut", seed=0, macros=False) -> str`

Encodes an image (file path or `PIL.Image`) into `.llmage` text.

- `size` — maximum base grid `(width, height)` (default `64×64`).
- `colors` — maximum palette size, 1–52 (default 16). Works even when the
  image has fewer distinct colours than requested.
- `save_to` — optional file to write the text to.
- `max_chars` — optional character budget. Tries smaller grids (keeping the
  aspect ratio of `size`) and palettes, scores candidates by reconstructed
  MSE and returns the best one that fits, e.g. `max_chars=2000` for LLM
  prompts. Raises `ValueError` if even the smallest grid cannot fit.
- `dither` (`none` / `floyd`), `quantizer` (`mediancut` / `kmeans` / `octree`),
  `seed` — palette quality options; k-means++ is reproducible.
- `macros` — extract repeated run sequences into an `R:` section when it
  shortens the output (off by default, so existing outputs do not change).
- Returns the `.llmage` string.

How it works: resizes → quantizes colours → detects textured (`*`) vs
smooth-gradient (`~`) areas via local variance → RLE-compresses rows
(comma-separated runs are unambiguous for every decoder version).

### `llmimg.decode(llmage_data, upscale=8, output_path="result.png", seed=None, frame=0, strict=False) -> PIL.Image`

Decodes `.llmage` text (or a path to a `.llmage` file) into a detailed image.

- `upscale` — enlarge factor (64×64 → 512×512 with `upscale=8`).
- `output_path` — file to save (default `result.png`; `None` skips saving).
- `seed` — optional integer seed for the procedural texture; use the same
  seed to get identical renders (`None` = random).
- `frame` — frame index for animated documents (default `0`; negative indices
  count from the end).
- `strict=True` — run `validate()` first and raise `LlmageParseError` on errors (warnings are allowed).
- Returns `PIL.Image` — RGB, or RGBA when the palette uses alpha.

`encode_animation(frames_or_gif, size=(64, 64), colors=16, ..., macros=False)`
creates an animated shared-palette `.llmage` (`;`-separated frames), and
`decode_animation(data, upscale=8, output_path=None, seed=None, duration=100,
loop=0, format=None, strict=False)` returns all frames and can save animated GIF, APNG (`-o out.png`) or
WebP (lossless). `--upscale`, `--seed` work the same way.

The parser is **fault-tolerant**: it repairs common LLM hallucinations —
unknown colour letters (nearest palette colour), wrong row widths
(trimmed/padded), missing rows, extra spaces, reversed tokens (`a4` → `4a`) and
glued runs (`4a4b`) — without crashing. Normal runs are matched first, so glued
runs decode as separate runs; commas are still recommended. Rendering: `~`
regions get Gaussian smoothing, `*` and material regions get procedural
textures via NumPy.

### `llmimg.get_prompt(style="realistic") -> str`

System prompt teaching any text LLM (ChatGPT, Claude, DeepSeek, Qwen, …) the
`.llmage` format. Includes the format rules (comma-separated runs) and two
verified reference examples (tree, landscape). Styles: `realistic` (default),
`artistic`, `anime`, `cyberpunk`, `minimal`, `isometric`, `pixel`,
`watercolor`, `cartoon`, `fantasy`, `surreal`, `noir`, `pastel`, `lowpoly`,
`3d_render`, `vaporwave`, `gaming`.

### `llmimg.compare(a, b, resize=True) -> QualityReport`

Compare two images (paths or `PIL.Image`) with PSNR, SSIM (mean over RGB
channels, 7×7 uniform window), MSE and MAE. If sizes differ and
`resize=True`, `b` is resized to `a` with Lanczos; `resize=False` raises
`ValueError`. Returns a `QualityReport` (`to_dict()`, `str()`).

Benchmark `.llmage` against JPEG/WebP at equal budgets:

```bash
python benchmarks/benchmark.py              # synthetic demo image
python benchmarks/benchmark.py photo.jpg --budgets 1000,2000,4000 --json
```

### `llmimg.validate(llmage_data) -> ValidationReport`

Checks structure and returns a structured report: `ok`, `width`, `height`,
`colors`, `rows`, `runs`, `chars`, `frames`, `macros`, `materials`,
`has_alpha`, `errors`, `warnings` (`to_dict()` for JSON, `summary()` for a
one-liner). Errors cover bad S/P sections, row counts/sums, undefined
letters/macros, bad/zero counts, glued runs, reversed tokens, macro cycles,
invalid modifiers and junk. Warnings cover unused palette letters/macros,
3-digit hex, opaque 8-digit alpha and a missing `P:` prefix.

### `llmimg.normalize(llmage_data) -> str`

Repairs common LLM mistakes (glued or reversed runs, wrong widths, missing
rows, unknown letters), expands macros, drops unused palette entries and
re-emits a canonical comma-separated one-line `.llmage` string (canonical
modifiers, alpha hex, `;` frames). Invalid headers raise `LlmageParseError`.

## CLI

Installed as `llmimg` (also `python -m llmimg`):

```bash
llmimg encode photo.jpg -o photo.llmage --size 64x64 --colors 16
llmimg encode photo.jpg --size 128x128 --max-chars 2000 --macros -o small.llmage
llmimg decode photo.llmage -o photo.png --upscale 8 --seed 7
llmimg encode-anim f1.png f2.png f3.png --size 32x32 -o anim.llmage
llmimg decode anim.llmage --animation -o anim.gif   # or .png (APNG) / .webp
llmimg decode anim.llmage --frame 2 -o frame2.png
llmimg validate photo.llmage            # --json for machine-readable output
llmimg normalize broken.llmage -o fixed.llmage   # '-' reads stdin; --check
llmimg info photo.llmage
llmimg prompt --style anime -o prompt.txt
```

Exit codes: `0` success, `1` invalid `.llmage` / processing error, `2` usage
or I/O error. Full flags and examples: [docs/CLI.md](docs/CLI.md).

## Web playground, MCP & VS Code

`llmimg web` serves the local playground (`llmimg/web/`, http://127.0.0.1:8000/):
live validation, normalize, PNG/RGBA/GIF rendering, image → `.llmage` encoding
with budget/dither/quantizers/macros, examples and gallery (`web/README.md`).
`llmimg-mcp` (or `llmimg mcp`) is a stdio MCP server exposing `encode`,
`decode`, `validate`, `normalize`, `get_prompt` (see [docs/MCP.md](docs/MCP.md)).
`editors/vscode/` adds `.llmage` highlighting, snippets and a playground command.

## Gallery & examples

- `examples/gallery/` — ready `.llmage` artworks with rendered PNGs:
  `cat`, `house`, `tree`
- `examples/generators/` — deterministic Python generators
  (`make_cat.py`, `make_house.py`, `make_tree.py`, `make_sunset.py`);
  each exposes `build(out_dir)`
- `img.llmage` + `img.png` — a 512×512 sunset written as a **human-readable
  multi-line file** (see below)
- `examples/demo.py` — full synthetic-landscape round trip

```bash
python examples/generators/make_cat.py     # rebuild examples/gallery/cat.*
python examples/generators/make_sunset.py  # rebuild img.llmage + img.png
python examples/demo.py
```

### Human-readable multi-line files

Whitespace and newlines between sections, palette entries and runs are
ignored, so a `.llmage` file does not have to be one long line. The repository
contains a complete example, [`img.llmage`](img.llmage):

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
Rendered result: [`img.png`](img.png).

> `S` is the **base grid**, not the output PNG size. `S:512x512` with
> `upscale=1` gives a 512×512 PNG; the usual `S:64x64` with `upscale=8` gives
> the same 512×512 PNG but ~10× less text — better for LLM prompts.

---

## AI skill (`@llimage`)

In this repository, `.opencode/skills/llimage/SKILL.md` is a universal skill
for OpenCode and other AI agents (Claude, ChatGPT, Cursor, Gemini): format
rules, verified examples, workflows, troubleshooting and a copy-paste
universal prompt. Install it for all OpenCode projects:

```bash
cp -r .opencode/skills/llimage ~/.config/opencode/skills/
```

Then mention `@llimage` in a prompt. Outside OpenCode, paste the skill's
"Universal prompt" section into your AI and render the result with
`llmimg.decode(...)`. After `pip install llmimg`, the same format rules are
available from `llmimg.get_prompt()`.

---

## Project layout

```
llmimg/
├── .opencode/skills/llimage/SKILL.md  # universal @llimage skill
├── llmimg/            # format.py, grid.py, encoder.py, animation.py,
│                      # decoder.py, textures.py, validator.py, normalizer.py,
│                      # report.py, macros.py, quantize.py, quality.py,
│                      # examples.py, playground.py, mcp_tools.py,
│                      # mcp_server.py, cli.py, prompts.py
├── llmimg/web/        # playground UI (index.html, app.js, style.css)
├── editors/vscode/    # .llmage syntax highlighting, snippets, playground command
├── img.llmage + img.png  # 512×512 sunset, human-readable multi-line example
├── examples/          # demo.py, generators/, gallery/ (cat, house, tree)
├── tests/             # pytest: API, artwork, format 1.1, CLI, web, MCP, editors
├── docs/              # FORMAT_SPEC, TECH_SPEC_RU, CLI, MCP, PUBLISHING, IDEAS
├── web/README.md      # playground guide & HTTP API
├── CHANGELOG.md / pyproject.toml / README.md / README.ru
```

## Development

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e .
python examples/demo.py
python -m pytest tests
```

### Roadmap & changelog

See [CHANGELOG.md](CHANGELOG.md) for release history (current: **0.2.0**; Russian:
[README.ru](README.ru)). Shipped: `*`/`~` rendering, tolerant parser, `seed`,
17 prompt styles, artwork tests, multi-line `img.llmage`, `@llimage` skill,
CLI, `validate()`/`normalize()`, `max_chars`, `compare()` (PSNR/SSIM),
dithering, k-means++, JPEG/WebP benchmark, CI + PyPI, format 1.1 (materials,
alpha, animation, macros), web playground, MCP, VS Code, `decode(strict=True)`,
fuzz tests, `docs/FORMAT_SPEC.md`. More ideas: [docs/IDEAS.md](docs/IDEAS.md).

---

## License

MIT
