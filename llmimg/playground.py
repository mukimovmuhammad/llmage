"""llmimg.playground — local web playground (stdlib ``http.server`` + llmimg).

Run with ``llmimg web`` (or ``python -m llmimg web``). The server only binds to
localhost by default and serves the static UI from ``llmimg/web/`` plus a small
JSON API:

- ``GET  /api/examples``, ``GET /api/health``
- ``POST /api/validate``  {text} → ValidationReport JSON
- ``POST /api/normalize`` {text} → {text}
- ``POST /api/decode``    {text, upscale, seed, frame, animated} → PNG or GIF
- ``POST /api/encode``    {image (data URL/base64), size, colors, ...} → {text}
- ``POST /api/prompt``    {style} → {prompt}
"""

from __future__ import annotations

import base64
import io
import json
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from PIL import Image

from . import (
    __version__,
    decode,
    decode_animation,
    encode,
    get_prompt,
    normalize,
    validate,
)
from .examples import get_examples
from .format import LlmageParseError

__all__ = ["Handler", "make_server", "serve"]

STATIC_DIR = Path(__file__).resolve().parent / "web"
MAX_BODY = 25 * 1024 * 1024  # 25 MB (base64 photos)


class _PayloadTooLarge(Exception):
    pass


def _parse_size(value: Any) -> tuple[int, int]:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        w, h = int(value[0]), int(value[1])
    else:
        try:
            w, h = (int(part) for part in str(value).lower().split("x", 1))
        except ValueError as exc:
            raise ValueError("size must look like WxH") from exc
    if not (1 <= w <= 256 and 1 <= h <= 256):
        raise ValueError("size must be between 1x1 and 256x256")
    return w, h


def _decode_image_payload(value: Any) -> Image.Image:
    raw_text = str(value or "")
    if raw_text.startswith("data:") and "," in raw_text:
        raw_text = raw_text.split(",", 1)[1]
    try:
        raw = base64.b64decode(raw_text, validate=False)
    except Exception as exc:  # noqa: BLE001 - any decode failure is user input
        raise ValueError("image must be base64-encoded") from exc
    if not raw:
        raise ValueError("image is empty")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            return im.convert("RGB")
    except Exception as exc:  # noqa: BLE001 - PIL raises several types
        raise ValueError(f"cannot read image: {exc}") from exc


class Handler(BaseHTTPRequestHandler):
    server_version = "llmimg-playground/" + __version__

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    # -- response helpers -------------------------------------------------

    def _send(self, status: int, body: bytes, ctype: str,
              extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": str(message)})

    def _static(self, name: str, ctype: str) -> None:
        try:
            data = (STATIC_DIR / name).read_bytes()
        except OSError:
            return self._error(404, "static file missing")
        self._send(200, data, ctype)

    # -- GET --------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._static("index.html", "text/html; charset=utf-8")
        if path == "/app.js":
            return self._static("app.js", "text/javascript; charset=utf-8")
        if path == "/style.css":
            return self._static("style.css", "text/css; charset=utf-8")
        if path == "/api/examples":
            return self._json(200, get_examples())
        if path == "/api/health":
            return self._json(200, {"ok": True, "version": __version__})
        return self._error(404, "not found")

    # -- POST -------------------------------------------------------------

    def _read_json(self) -> Dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            length = 0
        if length > MAX_BODY:
            raise _PayloadTooLarge(f"request body exceeds {MAX_BODY} bytes")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
        except _PayloadTooLarge as exc:
            return self._error(413, str(exc))
        except ValueError as exc:
            return self._error(400, str(exc))
        routes = {
            "/api/validate": self._api_validate,
            "/api/normalize": self._api_normalize,
            "/api/decode": self._api_decode,
            "/api/encode": self._api_encode,
            "/api/prompt": self._api_prompt,
        }
        handler = routes.get(path)
        if handler is None:
            return self._error(404, "not found")
        try:
            handler(payload)
        except (LlmageParseError, ValueError) as exc:
            self._error(400, str(exc))
        except Exception as exc:  # noqa: BLE001 - never kill the server thread
            self._error(500, f"internal error: {exc}")

    def _api_validate(self, payload: Dict[str, Any]) -> None:
        report = validate(str(payload.get("text", "")))
        self._json(200, report.to_dict())

    def _api_normalize(self, payload: Dict[str, Any]) -> None:
        self._json(200, {"text": normalize(str(payload.get("text", "")))})

    def _api_prompt(self, payload: Dict[str, Any]) -> None:
        style = str(payload.get("style", "realistic"))
        self._json(200, {"prompt": get_prompt(style)})

    def _api_decode(self, payload: Dict[str, Any]) -> None:
        text = str(payload.get("text", ""))
        upscale = int(payload.get("upscale", 8))
        frame = int(payload.get("frame", 0))
        seed_raw = payload.get("seed")
        seed = None if seed_raw in (None, "") else int(seed_raw)
        animated = bool(payload.get("animated", False))

        if animated:
            with tempfile.TemporaryDirectory() as tmp:
                gif_path = Path(tmp) / "animation.gif"
                frames = decode_animation(
                    text, upscale=upscale, output_path=gif_path, seed=seed,
                )
                if len(frames) > 1:
                    data = gif_path.read_bytes()
                    w, h = frames[0].size
                    return self._send(200, data, "image/gif", {
                        "X-Llmeal-Frames": str(len(frames)),
                        "X-Llmeal-Mode": frames[0].mode,
                        "X-Llmeal-Width": str(w),
                        "X-Llmeal-Height": str(h),
                    })
                image = frames[0]
        else:
            image = decode(
                text, upscale=upscale, output_path=None, seed=seed, frame=frame,
            )

        total = validate(text).frames or 1
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        w, h = image.size
        self._send(200, buf.getvalue(), "image/png", {
            "X-Llmeal-Frames": str(total),
            "X-Llmeal-Mode": image.mode,
            "X-Llmeal-Width": str(w),
            "X-Llmeal-Height": str(h),
        })

    def _api_encode(self, payload: Dict[str, Any]) -> None:
        image = _decode_image_payload(payload.get("image"))
        w, h = _parse_size(payload.get("size", "64x64"))
        colors = int(payload.get("colors", 16))
        max_chars_raw = payload.get("max_chars")
        max_chars = None if max_chars_raw in (None, "") else int(max_chars_raw)
        dither = str(payload.get("dither", "none"))
        quantizer = str(payload.get("quantizer", "mediancut"))
        seed = int(payload.get("seed", 0) or 0)
        macros = bool(payload.get("macros", False))
        text = encode(
            image, size=(w, h), colors=colors, max_chars=max_chars,
            dither=dither, quantizer=quantizer, seed=seed, macros=macros,
        )
        self._json(200, {"text": text, "chars": len(text)})


def make_server(host: str = "127.0.0.1", port: int = 8000,
                verbose: bool = False) -> ThreadingHTTPServer:
    """Create (but do not start) the playground HTTP server."""
    server = ThreadingHTTPServer((host, int(port)), Handler)
    server.daemon_threads = True
    server.verbose = verbose  # type: ignore[attr-defined]
    return server


def serve(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True,
          verbose: bool = False) -> None:
    """Serve the playground until interrupted (Ctrl+C)."""
    server = make_server(host, port, verbose)
    bound_host, bound_port = server.server_address[:2]
    url_host = "127.0.0.1" if bound_host in ("0.0.0.0", "") else bound_host
    url = f"http://{url_host}:{bound_port}/"
    print(f"llmimg playground: {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
