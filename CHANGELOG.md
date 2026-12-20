# Changelog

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
