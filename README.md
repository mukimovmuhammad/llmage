# llmimg

Open-source Python library that converts images into a **super-compressed text
format** `.llmage` — and back. Any text-based LLM can then “see” a picture as
a short line of text and generate new detailed imagery using only text tokens.

```bash
pip install llmimg
```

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
img.save("result.png")

# 3. Get a ready-made system prompt for any text LLM
prompt = llmimg.get_prompt(style="realistic")
```

---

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
| `D` | `16a/6a4b6a/...` | rows RLE-compressed, separated by `/` |

**RLE runs** — `<count><letter>[modifier]`:

- `16a` → 16 pixels of colour `a`
- `4b*` → 4 pixels of `b` **with procedural micro-texture** (foliage, bark, grass, clouds)
- `6a~` → 6 pixels of `a` **with smooth gradient / soft edges** (sky, water, shadows)

Example (tree, 16×16):

```
S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520|16a/16a/16a/4a8c4a/3a10c3a/2a12c*2a/1a14c*1a/1a6c*2b6c*1a/1a6c*2b6c*1a/1a14c*1a/2a2b8c*2b2a/3a2b6c*2b3a/4a2b4c2b4a/5a2b2c2b5a/7a2b7a/16a
```

---

## API

### `llmimg.encode(image_path, size=(64, 64), colors=16, save_to=None) -> str`

Encodes an image (file path or `PIL.Image`) into `.llmage` text.

- `size` — base grid `(width, height)` (default `64×64`).
- `colors` — palette size, 1–52 (default 16).
- `save_to` — optional file to write the text to.
- Returns the `.llmage` string.

How it works: resizes → quantizes colours → detects textured (`*`) vs
smooth-gradient (`~`) areas via local variance → RLE-compresses rows.

### `llmimg.decode(llmage_data, upscale=8, output_path="result.png", seed=None) -> PIL.Image`

Decodes `.llmage` text (or a path to a `.llmage` file) into a detailed image.

- `upscale` — enlarge factor (64×64 → 512×512 with `upscale=8`).
- `output_path` — file to save (default `result.png`; `None` skips saving).
- `seed` — optional integer seed for the procedural texture; use the same
  seed to get identical renders (`None` = random).
- Returns `PIL.Image`.

The parser is **fault-tolerant**: it fixes common LLM hallucinations —
unknown colour letters (mapped to the nearest palette colour), wrong row
widths (trimmed/padded to grid width), extra spaces, and reversed run tokens
(`a4` → `4a`) — without crashing.

Rendering: `~` regions get Gaussian smoothing to remove banding, `*` regions
get procedural fractal-noise grain/texture via NumPy.

### `llmimg.get_prompt(style="realistic") -> str`

System prompt teaching any text LLM (ChatGPT, Claude, DeepSeek, Qwen, …) the
`.llmage` format. Includes the format rules and two reference examples (tree,
landscape). Styles: `realistic` (default), `artistic`, `anime`,
`cyberpunk`, `minimal`, `isometric`, `pixel`, `watercolor`, `cartoon`,
`fantasy`, `surreal`, `noir`, `pastel`, `lowpoly`, `3d_render`,
`vaporwave`, `gaming`.

---

## Project layout

```
llmimg/
├── llmimg/
│   ├── __init__.py   # encode(), decode(), get_prompt()
│   ├── encoder.py    # photo → text
│   ├── decoder.py    # text → photo (tolerant parser + procedural render)
│   └── prompts.py    # system instructions & examples for LLMs
├── examples/demo.py  # full round-trip demo
├── tests/            # pytest tests
├── pyproject.toml
└── README.md
```

---

## Development

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -e .
python examples/demo.py
python -m pytest tests
```

### Roadmap

- [x] Core MVP: `encode` / `decode` (RLE + colour restoration)
- [x] Procedural engine: noise (`*`) and gradient (`~`) rendering
- [x] Fault tolerance: hallucination-repairing parser
- [x] `seed` parameter for reproducible renders
- [x] 17 prompt styles in `get_prompt`
- [ ] GitHub Actions CI (lint + tests) on push
- [ ] Auto-release workflow on tag push

---

## License

MIT
