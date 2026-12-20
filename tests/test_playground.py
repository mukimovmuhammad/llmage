"""Tests for the local web playground server and built-in examples."""

from __future__ import annotations

import base64
import io
import json
import threading
import urllib.error
import urllib.request

import pytest
from PIL import Image

import llmimg
from llmimg.examples import BUILTIN_EXAMPLES, get_examples
from llmimg.playground import STATIC_DIR, make_server


@pytest.fixture(scope="module")
def base_url():
    srv = make_server("127.0.0.1", 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    yield url
    srv.shutdown()
    srv.server_close()
    thread.join(timeout=5)


def _header(headers, name: str):
    for key, value in headers.items():
        if key.lower() == name.lower():
            return value
    return None


def _get(base: str, path: str):
    try:
        with urllib.request.urlopen(base + path, timeout=15) as res:
            return res.status, dict(res.headers), res.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def _post(base: str, path: str, payload, raw: bool = False):
    if raw:
        data = payload
    else:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        base + path, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return res.status, dict(res.headers), res.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def test_builtin_examples_are_valid_and_cover_format_11():
    ids = [e["id"] for e in BUILTIN_EXAMPLES]
    assert {"tree", "landscape", "materials", "macros", "alpha", "animation"} <= set(ids)
    for entry in BUILTIN_EXAMPLES:
        report = llmimg.validate(entry["text"])
        assert report.ok, (entry["id"], report.errors)
        assert report.warnings == [], (entry["id"], report.warnings)

    by_id = {e["id"]: e["text"] for e in BUILTIN_EXAMPLES}
    assert llmimg.validate(by_id["materials"]).materials == ["b", "g", "s", "w"]
    assert llmimg.validate(by_id["macros"]).macros == 2
    assert llmimg.validate(by_id["alpha"]).has_alpha is True
    assert llmimg.validate(by_id["animation"]).frames == 3
    assert llmimg.decode(by_id["alpha"], upscale=1, output_path=None).mode == "RGBA"
    assert len(llmimg.decode_animation(by_id["animation"], upscale=1)) == 3


def test_get_examples_includes_gallery_in_repository():
    items = get_examples(include_gallery=True)
    ids = {e["id"] for e in items}
    assert {"gallery-cat", "gallery-house", "gallery-tree"} <= ids
    assert len(get_examples(include_gallery=False)) == len(BUILTIN_EXAMPLES)
    for entry in items:
        assert {"id", "name", "text", "note"} <= set(entry)
        assert llmimg.validate(entry["text"]).ok, entry["id"]


def test_static_assets_and_navigation(base_url):
    assert (STATIC_DIR / "index.html").is_file()
    for path, needle, ctype in (
        ("/", b"llmimg", "text/html"),
        ("/index.html", b"app.js", "text/html"),
        ("/app.js", b"/api/decode", "javascript"),
        ("/style.css", b":root", "text/css"),
    ):
        status, headers, body = _get(base_url, path)
        assert status == 200 and needle in body, path
        assert ctype in _header(headers, "Content-Type").lower()
    status, _, body = _get(base_url, "/api/health")
    assert status == 200
    health = json.loads(body)
    assert health == {"ok": True, "version": llmimg.__version__}
    for missing in ("/nope", "/api/nope", "/../pyproject.toml"):
        status, _, body = _get(base_url, missing)
        assert status == 404 and "error" in json.loads(body), missing


def test_examples_validate_normalize_and_prompt_endpoints(base_url):
    status, _, body = _get(base_url, "/api/examples")
    items = json.loads(body)
    assert status == 200 and len(items) >= len(BUILTIN_EXAMPLES)
    assert items[0]["id"] == "tree"

    status, _, body = _post(base_url, "/api/validate",
                            {"text": "S:4x1|P:a=#ff0000|4a"})
    report = json.loads(body)
    assert status == 200 and report["ok"] is True and report["width"] == 4

    status, _, body = _post(base_url, "/api/validate",
                            {"text": "S:4x1|P:a=#ff0000|a4"})
    report = json.loads(body)
    assert status == 200 and report["ok"] is False
    assert any("reversed run" in e for e in report["errors"])

    status, _, body = _post(base_url, "/api/normalize",
                            {"text": "S:4x1|P:a=#f00,b=#0f0|a2a"})
    assert status == 200
    assert json.loads(body)["text"] == "S:4x1|P:a=#ff0000|4a"

    status, _, body = _post(base_url, "/api/prompt", {"style": "anime"})
    prompt = json.loads(body)["prompt"]
    assert status == 200 and ".llmage" in prompt and len(prompt) > 500


def test_decode_endpoint_png_rgba_frames_and_gif(base_url):
    status, headers, body = _post(base_url, "/api/decode", {
        "text": "S:4x2|P:a=#ff0000,b=#00ff00|2a,2b/4b", "upscale": 2, "seed": 1,
    })
    assert status == 200 and body.startswith(b"\x89PNG\r\n\x1a\n")
    assert _header(headers, "Content-Type") == "image/png"
    assert _header(headers, "X-Llmeal-Mode") == "RGB"
    assert _header(headers, "X-Llmeal-Frames") == "1"
    im = Image.open(io.BytesIO(body))
    assert im.size == (8, 4) and im.mode == "RGB"
    assert im.getpixel((0, 0)) == (255, 0, 0) and im.getpixel((7, 3)) == (0, 255, 0)

    rgba = "S:4x1|P:a=#ff000080,b=#00ff00|2a,2b"
    status, headers, body = _post(base_url, "/api/decode",
                                  {"text": rgba, "upscale": 1, "seed": 1})
    assert status == 200 and _header(headers, "X-Llmeal-Mode") == "RGBA"
    im = Image.open(io.BytesIO(body))
    assert im.mode == "RGBA" and im.getpixel((0, 0)) == (255, 0, 0, 128)

    frames = "S:4x2|P:a=#ff0000,b=#0000ff|4a/4a;4b/4b"
    status, headers, body = _post(base_url, "/api/decode",
                                  {"text": frames, "upscale": 1, "seed": 1, "frame": 1})
    assert status == 200 and _header(headers, "X-Llmeal-Frames") == "2"
    im = Image.open(io.BytesIO(body))
    assert im.getpixel((0, 0)) == (0, 0, 255)

    status, _, body = _post(base_url, "/api/decode",
                            {"text": frames, "upscale": 1, "frame": 5})
    assert status == 400 and "frame 5 out of range" in json.loads(body)["error"]

    anim = next(e["text"] for e in BUILTIN_EXAMPLES if e["id"] == "animation")
    status, headers, body = _post(base_url, "/api/decode",
                                  {"text": anim, "upscale": 2, "seed": 1, "animated": True})
    assert status == 200 and body.startswith(b"GIF89a")
    assert _header(headers, "Content-Type") == "image/gif"
    assert _header(headers, "X-Llmeal-Frames") == "3"
    im = Image.open(io.BytesIO(body))
    assert getattr(im, "n_frames", 1) == 3

    status, _, body = _post(base_url, "/api/decode",
                            {"text": "not a document", "upscale": 1})
    assert status == 400 and "error" in json.loads(body)


def test_encode_endpoint_and_input_errors(base_url):
    arr = Image.new("RGB", (24, 16), (0, 0, 0))
    for x in range(24):
        for y in range(16):
            arr.putpixel((x, y), (x * 10, y * 15, 120))
    buf = io.BytesIO()
    arr.save(buf, format="PNG")
    data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    status, _, body = _post(base_url, "/api/encode", {
        "image": data_url, "size": "12x8", "colors": 4, "seed": 1, "macros": True,
    })
    payload = json.loads(body)
    assert status == 200 and payload["chars"] == len(payload["text"])
    report = llmimg.validate(payload["text"])
    assert report.ok and report.width == 12 and report.height == 8
    decoded = llmimg.decode(payload["text"], upscale=1, output_path=None, seed=1)
    assert decoded.size == (12, 8)

    status, _, body = _post(base_url, "/api/encode", {
        "image": base64.b64encode(buf.getvalue()).decode(),
        "size": "12x8", "colors": 4, "max_chars": 120,
    })
    payload = json.loads(body)
    assert status == 200 and len(payload["text"]) <= 120
    assert llmimg.validate(payload["text"]).ok

    for bad in (
        {"size": "12x8"},
        {"image": "!!!not-base64!!!", "size": "12x8"},
        {"image": data_url, "size": "0x8"},
        {"image": data_url, "size": "12x8", "colors": 999},
        {"image": data_url, "size": "12x8", "dither": "bayer"},
        {"image": data_url, "size": "12x8", "quantizer": "magic"},
        {"image": data_url, "size": "12x8", "max_chars": 10},
    ):
        status, _, body = _post(base_url, "/api/encode", bad)
        assert status == 400, bad
        assert "error" in json.loads(body), bad

    status, _, body = _post(base_url, "/api/validate", b"{broken json", raw=True)
    assert status == 400 and "invalid JSON" in json.loads(body)["error"]
    status, _, body = _post(base_url, "/api/validate", [1, 2, 3])
    assert status == 400 and "object" in json.loads(body)["error"]
    status, _, body = _post(base_url, "/api/validate", {})
    assert status == 200 and json.loads(body)["ok"] is False
    status, _, body = _post(base_url, "/api/unknown", {})
    assert status == 404
