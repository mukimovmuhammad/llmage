# Changelog

## 0.2.0 — 2026-12-20

### Added

- **`validate()` / `normalize()`** (`llmimg/validator.py`) — structured
  `ValidationReport` (errors, warnings, stats) and a canonical re-emitter that
  repairs glued/reversed runs, widths, missing rows and trims unused palette
  entries.
- **CLI** — `llmimg` / `python -m llmimg` with `encode`, `decode`, `validate`
  (`--json`), `normalize` (`-o`, `--check`, stdin via `-`), `info` and
  `prompt`; console script registered in `pyproject.toml`.
- Shared parser moved to `llmimg/format.py`; tolerant grid builder now caps
  run counts to the row width (no memory blow-up on giant counts).
- **Budget encoder** — `encode(..., max_chars=N)` and CLI `--max-chars`:
  automatically shrinks the grid (same aspect ratio) and palette to fit a
  character budget, choosing the best candidate by reconstructed MSE.
- **Quality metrics** — `compare(a, b)` with PSNR / SSIM / MSE / MAE
  (`llmimg/quality.py`, `QualityReport`); exported as `llmimg.compare`.
- **Quantization options** — `encode(..., quantizer="mediancut"|"kmeans"|"octree",
  dither="none"|"floyd", seed=0)` (`llmimg/quantize.py`); CLI flags `--dither`,
  `--quantizer`, `--seed`. Floyd–Steinberg palette mapping pads unused palette
  slots with the last colour, so dithering never picks phantom black.
- **Benchmark** — `benchmarks/benchmark.py` compares `.llmage` (character
  budget) with JPEG/WebP (byte budget) using PSNR/SSIM, table or `--json`.
- `LANDSCAPE_EXAMPLE` in prompts is now fully merged/canonical.
- **CI/CD**: `.github/workflows/ci.yml` runs pytest on Python 3.10–3.14 ×
  Linux/Windows/macOS plus build + `twine check`; `publish.yml` publishes to
  PyPI on `v*` tags via Trusted Publishing (OIDC, no tokens). Setup guide:
  `docs/PUBLISHING.md`; CLI reference moved to `docs/CLI.md`.
- **Format 1.1** (backward compatible, `llmimg/format.py`, `grid.py`,
  `textures.py`):
  - **Materials**: `*g` grass, `*f` foliage, `*w` water, `*b` brick, `*s` sky;
    modifiers combine (`*g~`, `*~`, canonical order material then `~`).
  - **Transparency**: 8-digit hex `#rrggbbaa`; `decode` returns RGBA when any
    palette alpha < 255, RGB otherwise.
  - **Animation**: frames separated by `;`; `encode_animation()` (shared
    palette across frames, accepts frames/GIF/WebP), `decode_animation()`
    (returns frames, saves animated GIF/APNG/WebP), `decode(..., frame=N)`.
  - **Macros**: `R:name=runs;...` section after the data (accepted anywhere
    after `P`), `@name` / `N@name` references, nested macros, cycle detection;
    `encode(..., macros=True)` / `--macros` extracts repeated run sequences.
  - `validate()` / `normalize()` understand all 1.1 features: `frames`,
    `macros`, `materials`, `has_alpha`; warnings for unused macros; `normalize`
    expands macros and merges identical runs.
  - CLI: `encode --macros`, `decode --frame`, `--animation`, `--duration`,
    new `encode-anim` command; `info`/`validate` show frames, alpha, materials.
  - `get_prompt()` / `FORMAT_RULES` describe the 1.1 extensions.
- **Web playground** — `llmimg web` serves `llmimg/web/` (bundled as package
  data) via stdlib `http.server`: live validation, normalize, PNG/RGBA/GIF
  rendering, image → `.llmage` encoding with budget/dither/quantizers/macros,
  built-in format-1.1 examples and gallery (`web/README.md`, JSON API).
- **MCP server** — `llmimg-mcp`, `llmimg mcp`, `python -m llmimg.mcp_server`:
  stdio JSON-RPC 2.0 without an SDK; tools `encode`, `decode`, `validate`,
  `normalize`, `get_prompt` returning text/image content (`llmimg/mcp_tools.py`,
  `docs/MCP.md`).
- **VS Code extension** — `editors/vscode/`: TextMate grammar for format 1.1
  (sections, palette/hex, runs, materials, macro defs/refs, separators,
  reversed-run errors), snippets, language configuration and
  `llmimg: Open web playground` command.
- **Strict decoding** — `decode(..., strict=True)` and
  `decode_animation(..., strict=True)` run `validate()` first and raise
  `LlmageParseError` (listing errors, truncated after 5) when the document is
  invalid; warnings remain allowed. New CLI flag `llmimg decode --strict`.
  Default mode stays tolerant.
- **Fuzz tests** — `tests/test_fuzz.py`: deterministic random/mutated
  documents, validate/normalize stability, normalize round-trip pixel
  equality, strict-mode consistency with `validate()`, error truncation and
  the `--strict` CLI flag.
- **Documentation** — `docs/FORMAT_SPEC.md` (format 1.1 EBNF, section
  semantics, tolerant vs strict behaviour table, token cost table, worked
  examples), Russian guide `README.ru`; README/CLI docs updated.
- **Typing marker** — `llmimg/py.typed` shipped in the package
  (`[tool.setuptools.package-data]`); `web/*` and `py.typed` are verified to be
  present in the built wheel.
- **Skill** — `.opencode/skills/llimage/SKILL.md` (and the installed global
  copy) updated for 0.2.0 and format 1.1: materials, alpha, animation, macros,
  `validate`/`normalize`, strict mode, CLI, playground and MCP; verified
  examples kept.

## 0.1.3 — 2026-12-20

### Added

- **`@llimage` skill** — a universal Markdown skill for OpenCode, Claude,
  ChatGPT, Cursor, Gemini and other agents
  (`.opencode/skills/llimage/SKILL.md`): format spec, verified examples,
  workflows, tolerance rules, troubleshooting, a pre-decode checklist and a
  copy-paste universal prompt. The old `@llmage` skill was renamed.
- `img.llmage` + `img.png` — a 512×512 sunset written as a human-readable
  multi-line file (S / P / D sections, one grid row per line), generated by
  `examples/generators/make_sunset.py`.
- Test for the multi-line example: structure, comma-separated runs, row sums,
  PNG reproducibility and sunset colours.

### Fixed

- Example generators now put the repository root first on `sys.path`, so
  running `python examples/generators/...` uses the checkout instead of an
  older installed `llmimg`.

### Changed

- README documents multi-line `.llmage` files and the universal AI skill.

## 0.1.2 — 2026-12-20

### Fixed

- **Decoder corrupted runs written without commas.** `5a6c` was rewritten by
  the reversed-token repair (`a6` → `6a`) and collapsed into one colour.
  Rows are now scanned left-to-right: normal `<count><letter>` runs are
  matched first and reversed tokens (`a4` → `4a`) are only repaired as a
  fallback. Glued runs now decode correctly and reversed tokens remain
  tolerated.
- **Encoder emitted runs without commas.** `encode()` now joins runs with
  commas (`4a,4b`), so its output is unambiguous for every decoder version.
- **`encode(..., colors=N)` crashed with `IndexError`** when the image had
  fewer than `N` distinct colours. The Pillow palette is now padded to the
  requested size.
- `get_prompt()` examples are now comma-separated and verified to render;
  `TREE_EXAMPLE` uses the 5-colour tree.
- README format example updated.

### Added

- `tests/test_artwork.py` — gallery validation, generator reproducibility and
  a synthetic photo `encode → decode` round-trip check.
- `tests/test_llmimg.py` — regression tests for glued runs, reversed tokens,
  comma-safe encoder output, palette padding, prompt examples and tolerance.
- `examples/gallery/` — ready artworks (`cat`, `house`, `tree`: `.llmage` +
  rendered PNG) and `examples/generators/` — their deterministic generators.
- `docs/TECH_SPEC_RU.md` (moved from root), `docs/IDEAS.md`, `CHANGELOG.md`.

### Changed

- Repository layout reorganised; artwork outputs consolidated in
  `examples/gallery/`.
- `llmimg.__version__` = `0.1.2`, `LlmageParseError` exported in `__all__`.

## 0.1.1

- `seed` parameter for reproducible renders, 11 extra prompt styles, real
  repository URLs.

## 0.1.0

- Initial MVP: `encode` / `decode` / `get_prompt`.
