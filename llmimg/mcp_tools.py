"""llmimg.mcp_tools — tool schemas and handlers for the MCP server."""

from __future__ import annotations

import base64
import io
import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from PIL import Image

from . import (
    decode,
    decode_animation,
    encode,
    get_prompt,
    normalize,
    validate,
)

__all__ = ["TOOLS", "call_tool"]

_TEXT_OR_PATH = {
    "text": {"type": "string", "description": ".llmage document text"},
    "llmage_path": {"type": "string", "description": "path to a .llmage file"},
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "encode",
        "description": (
            "Encode an image (base64/data URL or local path) into compact "
            ".llmage text (format 1.1: materials, alpha, macros)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "image_base64": {
                    "type": "string",
                    "description": "PNG/JPEG/WebP/GIF as base64 or data URL",
                },
                "image_path": {"type": "string", "description": "local image path"},
                "size": {"type": "string", "default": "64x64",
                         "description": "base grid WxH (max 256x256)"},
                "colors": {"type": "integer", "default": 16, "minimum": 1,
                           "maximum": 52},
                "max_chars": {"type": "integer",
                              "description": "optional character budget"},
                "dither": {"type": "string", "enum": ["none", "floyd"],
                           "default": "none"},
                "quantizer": {"type": "string",
                              "enum": ["mediancut", "kmeans", "octree"],
                              "default": "mediancut"},
                "seed": {"type": "integer", "default": 0},
                "macros": {"type": "boolean", "default": False,
                           "description": "extract R: macros when shorter"},
            },
            "anyOf": [{"required": ["image_base64"]},
                      {"required": ["image_path"]}],
        },
    },
    {
        "name": "decode",
        "description": (
            "Render .llmage text (or a .llmage file) to a PNG image (or an "
            "animated GIF with format='gif'). Returns image content."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                **_TEXT_OR_PATH,
                "upscale": {"type": "integer", "default": 8, "minimum": 1,
                            "maximum": 32},
                "seed": {"type": "integer",
                         "description": "optional seed for deterministic textures"},
                "frame": {"type": "integer", "default": 0},
                "format": {"type": "string", "enum": ["png", "gif"],
                           "default": "png"},
                "save_to": {"type": "string",
                            "description": "optional output file path"},
            },
            "anyOf": [{"required": ["text"]},
                      {"required": ["llmage_path"]}],
        },
    },
    {
        "name": "validate",
        "description": (
            "Validate .llmage text and return a JSON report: ok, grid size, "
            "colours, frames, macros, materials, alpha, errors, warnings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": _TEXT_OR_PATH,
            "anyOf": [{"required": ["text"]},
                      {"required": ["llmage_path"]}],
        },
    },
    {
        "name": "normalize",
        "description": (
            "Repair common .llmage mistakes (glued/reversed runs, widths, "
            "missing rows, unknown letters), expand macros and emit canonical "
            "one-line text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": _TEXT_OR_PATH,
            "anyOf": [{"required": ["text"]},
                      {"required": ["llmage_path"]}],
        },
    },
    {
        "name": "get_prompt",
        "description": (
            "Return a ready-made system prompt that teaches a text LLM to "
            "generate .llmage images."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "style": {"type": "string", "default": "realistic",
                          "description": "e.g. realistic, anime, watercolor, "
                                         "cyberpunk, pixel, isometric, noir"},
            },
        },
    },
]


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


def _document_from_args(args: Dict[str, Any]) -> str:
    text = args.get("text")
    if text is not None and str(text).strip():
        return str(text)
    path = args.get("llmage_path")
    if path:
        return Path(str(path)).read_text(encoding="utf-8")
    raise ValueError("provide 'text' or 'llmage_path'")


def _image_from_args(args: Dict[str, Any]) -> Image.Image:
    b64 = args.get("image_base64")
    if b64:
        raw_text = str(b64)
        if raw_text.startswith("data:") and "," in raw_text:
            raw_text = raw_text.split(",", 1)[1]
        raw = base64.b64decode(raw_text, validate=False)
        with Image.open(io.BytesIO(raw)) as im:
            return im.convert("RGB")
    path = args.get("image_path")
    if path:
        with Image.open(str(path)) as im:
            return im.convert("RGB")
    raise ValueError("provide 'image_base64' or 'image_path'")


def _tool_encode(args: Dict[str, Any]) -> List[Dict[str, Any]]:
    image = _image_from_args(args)
    w, h = _parse_size(args.get("size", "64x64"))
    max_chars = args.get("max_chars")
    text = encode(
        image,
        size=(w, h),
        colors=int(args.get("colors", 16)),
        max_chars=None if max_chars in (None, "") else int(max_chars),
        dither=str(args.get("dither", "none")),
        quantizer=str(args.get("quantizer", "mediancut")),
        seed=int(args.get("seed", 0) or 0),
        macros=bool(args.get("macros", False)),
    )
    return [{"type": "text", "text": text}]


def _tool_decode(args: Dict[str, Any]) -> List[Dict[str, Any]]:
    text = _document_from_args(args)
    upscale = int(args.get("upscale", 8))
    seed_raw = args.get("seed")
    seed: Optional[int] = None if seed_raw is None else int(seed_raw)
    frame = int(args.get("frame", 0))
    fmt = str(args.get("format", "png")).lower()
    save_to = args.get("save_to")
    mime, data, info = "image/png", b"", ""

    if fmt == "gif":
        with tempfile.TemporaryDirectory() as tmp:
            gif_path = Path(tmp) / "out.gif"
            frames = decode_animation(
                text, upscale=upscale, output_path=gif_path, seed=seed,
            )
            if len(frames) > 1:
                data, mime = gif_path.read_bytes(), "image/gif"
                w, h = frames[0].size
                info = f"{w}x{h} {frames[0].mode}, {len(frames)} frames"
            elif frames:
                image = frames[0]
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                data = buf.getvalue()
                info = f"{image.size[0]}x{image.size[1]} {image.mode}, 1 frame"
    else:
        image = decode(
            text, upscale=upscale, output_path=None, seed=seed, frame=frame,
        )
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        data = buf.getvalue()
        total = validate(text).frames or 1
        info = f"{image.size[0]}x{image.size[1]} {image.mode}, frame {frame}/{total}"

    note = ""
    if save_to:
        out_path = Path(str(save_to))
        out_path.write_bytes(data)
        note = f"; saved to {out_path}"
    return [
        {"type": "image", "data": base64.b64encode(data).decode("ascii"),
         "mimeType": mime},
        {"type": "text", "text": f"Decoded {info}{note}"},
    ]


def _tool_validate(args: Dict[str, Any]) -> List[Dict[str, Any]]:
    report = validate(_document_from_args(args))
    return [{"type": "text",
             "text": json.dumps(report.to_dict(), ensure_ascii=False, indent=2)}]


def _tool_normalize(args: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [{"type": "text", "text": normalize(_document_from_args(args))}]


def _tool_get_prompt(args: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [{"type": "text", "text": get_prompt(str(args.get("style", "realistic")))}]


_HANDLERS = {
    "encode": _tool_encode,
    "decode": _tool_decode,
    "validate": _tool_validate,
    "normalize": _tool_normalize,
    "get_prompt": _tool_get_prompt,
}


def call_tool(name: str, arguments: Any) -> Dict[str, Any]:
    """Execute an MCP tool and return a CallToolResult dict."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return {"content": [{"type": "text", "text": f"unknown tool: {name}"}],
                "isError": True}
    if not isinstance(arguments, dict):
        return {"content": [{"type": "text",
                             "text": "arguments must be an object"}],
                "isError": True}
    try:
        content = handler(arguments)
    except Exception as exc:  # noqa: BLE001 - tool errors go back to the client
        return {"content": [{"type": "text",
                             "text": f"{type(exc).__name__}: {exc}"}],
                "isError": True}
    return {"content": content, "isError": False}
