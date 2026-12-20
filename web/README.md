# Web playground

The interactive `.llmage` playground ships inside the Python package
(`llmimg/web/`: `index.html`, `app.js`, `style.css`) so `pip install llmimg`
includes it. Start it from the repository or after installation:

```bash
llmimg web                 # http://127.0.0.1:8000/ (opens the browser)
llmimg web --port 9000 --no-browser
python -m llmimg web --host 0.0.0.0 --port 8000
```

The server uses only the Python standard library (`http.server`) plus the
regular `llmimg` dependencies (Pillow + NumPy).

## What it can do

- **Validate** pasted `.llmage` text live (errors, warnings, grid size,
  colours, frames, alpha, macros, materials).
- **Decode** to PNG in the browser with `upscale`, `seed` and `frame`
  controls; RGBA palettes produce RGBA PNGs; `Play animation (GIF)` renders
  every `;`-separated frame into an animated GIF.
- **Normalize** broken LLM output (repair widths/runs, expand macros, merge
  runs, drop unused colours).
- **Encode** a local image (PNG/JPEG/WebP/GIF) to `.llmage` with size, colours,
  `max_chars` budget, dithering, quantizer, palette seed and macro extraction.
- **Examples**: tree, landscape, format-1.1 materials/macros/alpha/animation
  demos and the `examples/gallery` artworks (`cat`, `house`, `tree`).

## HTTP API (stdlib, JSON)

| Method | Path | Body / result |
| --- | --- | --- |
| `GET` | `/api/examples` | list of `{id, name, text, note}` |
| `GET` | `/api/health` | `{ok, version}` |
| `POST` | `/api/validate` | `{text}` → `ValidationReport.to_dict()` |
| `POST` | `/api/normalize` | `{text}` → `{text}` |
| `POST` | `/api/decode` | `{text, upscale?, seed?, frame?, animated?}` → PNG or GIF bytes |
| `POST` | `/api/encode` | `{image (data URL/base64), size?, colors?, max_chars?, dither?, quantizer?, seed?, macros?}` → `{text, chars}` |
| `POST` | `/api/prompt` | `{style}` → `{prompt}` |

Decode responses carry `X-Llmeal-Frames`, `X-Llmeal-Mode`, `X-Llmeal-Width`
and `X-Llmeal-Height` headers. Errors are JSON `{error: "..."}` with status
`400` (invalid input), `404` (unknown path) or `413` (body over 25 MB).

The server binds to `127.0.0.1` by default. It only serves files from
`llmimg/web/` and never accepts arbitrary filesystem paths over HTTP.
