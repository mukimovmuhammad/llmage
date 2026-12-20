"""llmimg.decoder — .llmage text → image (format 1.1).

Supports materials, RGBA palettes, multi-frame documents and macros. The
parser is deliberately tolerant: it repairs the most common LLM
"hallucinations" instead of crashing.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Tuple, Union

import numpy as np
from PIL import Image

from .format import LlmageParseError, parse_document
from .grid import build_frames
from .textures import (
    gaussian_blur,
    make_material_texture,
    make_texture,
    upsample_mask,
)
from .validator import validate

__all__ = ["decode", "decode_animation", "LlmageParseError"]


def _render_frame(width: int, height: int, palette: dict, frame: tuple,
                  upscale: int, seed: Optional[int]) -> Image.Image:
    grid, star, tilde, mat = frame
    letters = list(palette)
    rgb = np.array([palette[lt][:3] for lt in letters], dtype=np.float64)
    base_small = rgb[grid]  # h × w × 3

    W, H = width * upscale, height * upscale
    base_img = Image.fromarray(base_small.astype(np.uint8)).resize(
        (W, H), Image.BICUBIC
    )
    base = np.asarray(base_img, dtype=np.float64)

    star_w = upsample_mask(star, W, H)
    tilde_w = upsample_mask(tilde, W, H)
    smooth_region = bool(tilde_w.max() > 0)
    sigma = max(1.0, upscale * 0.2)

    out = base
    # --- smooth-gradient regions (~): soften and blend edges ---
    if smooth_region:
        smooth = gaussian_blur(base, sigma)
        out = base + (smooth - base) * tilde_w[..., None]

    # --- textured regions (* and material variants) ---
    if star_w.max() > 0:
        lum = 0.299 * base[..., 0] + 0.587 * base[..., 1] + 0.114 * base[..., 2]
        rng = np.random.default_rng(seed)
        materials = bool(mat.size) and bool((mat != "").any())
        if not materials:
            # Exact legacy 1.0 path (keeps existing renders byte-identical).
            tex = make_texture(rng, (H, W), lum)
            out = out + tex * star_w[..., None]
        else:
            generic = star & (mat == "")
            generic_w = upsample_mask(generic, W, H)
            if generic_w.max() > 0:
                tex = make_texture(rng, (H, W), lum)
                out = out + tex * generic_w[..., None]
            for name in sorted(set(mat.ravel().tolist()) - {""}):
                mw = upsample_mask(mat == name, W, H)
                if mw.max() <= 0:
                    continue
                tex_m = make_material_texture(name, rng, (H, W), lum, upscale)
                out = out + tex_m * mw[..., None]

    alphas = [palette[lt][3] for lt in letters]
    has_alpha = any(a < 255 for a in alphas)
    if not has_alpha:
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))

    alpha_small = np.array(alphas, dtype=np.float64)[grid]
    alpha_img = Image.fromarray(alpha_small.astype(np.uint8)).resize(
        (W, H), Image.BICUBIC
    )
    alpha = np.asarray(alpha_img, dtype=np.float64)
    if smooth_region:
        alpha = alpha + (gaussian_blur(alpha, sigma) - alpha) * tilde_w
    rgba = np.dstack([np.clip(out, 0, 255), np.clip(alpha, 0, 255)])
    return Image.fromarray(rgba.astype(np.uint8))


def _select_frame(frames: List[tuple], frame: int) -> tuple:
    n = len(frames)
    idx = int(frame)
    if idx < 0:
        idx += n
    if not 0 <= idx < n:
        raise ValueError(f"frame {frame} out of range (document has {n} frame(s))")
    return frames[idx]


def _check_upscale(upscale: int) -> int:
    upscale = int(upscale)
    if upscale < 1:
        raise ValueError("upscale must be >= 1")
    return upscale


def _check_strict(llmage_data) -> None:
    report = validate(llmage_data)
    if report.ok:
        return
    detail = "; ".join(report.errors[:5])
    if len(report.errors) > 5:
        detail += f"; … and {len(report.errors) - 5} more"
    raise LlmageParseError(f"invalid .llmage: {detail}")


def decode(llmage_data: Union[str, bytes, Path],
           upscale: int = 8,
           output_path: Optional[Union[str, Path]] = "result.png",
           seed: Optional[int] = None,
           frame: int = 0,
           strict: bool = False) -> Image.Image:
    """Decode a .llmage string (or file path) back into a PIL.Image.

    Args:
        llmage_data: the .llmage text, raw bytes, or a path to a file.
        upscale: how many times to enlarge the base grid (default 8).
        output_path: optional file to save the result to (default
            ``result.png``; pass ``None`` to skip saving).
        seed: optional RNG seed for the procedural texture.
        frame: frame index for animated documents (default 0; negative
            indices count from the end).
        strict: when True, raise :class:`LlmageParseError` for documents that
            :func:`llmimg.validate` reports as invalid instead of repairing
            them (default False = tolerant).

    Returns:
        A PIL.Image (RGB, or RGBA when any palette colour has alpha < 255).
    """
    upscale = _check_upscale(upscale)
    if strict:
        _check_strict(llmage_data)
    doc = parse_document(llmage_data)
    frames = build_frames(doc)
    selected = _select_frame(frames, frame)
    result = _render_frame(doc.width, doc.height, doc.palette, selected,
                           upscale, seed)
    if output_path is not None:
        result.save(output_path)
    return result


def _save_animation(frames: List[Image.Image], output_path,
                    duration: int, loop: int, format: Optional[str]) -> None:
    path = Path(output_path)
    fmt = (format or path.suffix.lstrip(".") or "gif").upper()
    if fmt == "APNG":
        fmt = "PNG"
    if fmt == "GIF":
        has_alpha = any(
            im.mode == "RGBA" and im.getchannel("A").getextrema()[0] < 128
            for im in frames
        )
        pal_frames = []
        for im in frames:
            rgba = im.convert("RGBA")
            p = rgba.convert("RGB").quantize(
                colors=255, method=Image.Quantize.MEDIANCUT
            )
            pal = list(p.getpalette() or [])[:765]
            pal += [0, 0, 0] * (255 - len(pal) // 3)
            p.putpalette(pal[:768])
            if has_alpha:
                mask = rgba.getchannel("A").point(
                    lambda a: 255 if a < 128 else 0
                )
                p.paste(255, mask=mask)
            pal_frames.append(p)
        kwargs = dict(
            format="GIF", save_all=True, append_images=pal_frames[1:],
            duration=int(duration), loop=int(loop), optimize=False, disposal=2,
        )
        if has_alpha:
            kwargs["transparency"] = 255
        pal_frames[0].save(path, **kwargs)
        return
    kwargs = dict(
        format=fmt, save_all=True, append_images=frames[1:],
        duration=int(duration), loop=int(loop),
    )
    if fmt == "WEBP":
        kwargs["lossless"] = True
    frames[0].save(path, **kwargs)


def decode_animation(llmage_data: Union[str, bytes, Path],
                     upscale: int = 8,
                     output_path: Optional[Union[str, Path]] = None,
                     seed: Optional[int] = None,
                     duration: int = 100,
                     loop: int = 0,
                     format: Optional[str] = None,
                     strict: bool = False) -> List[Image.Image]:
    """Decode every frame of an animated .llmage document.

    Returns the list of rendered frames. When ``output_path`` is given the
    frames are also written as an animated GIF, APNG (``.png``/``.apng``) or
    WebP, chosen by the file extension or ``format``. ``strict=True`` raises
    :class:`LlmageParseError` for invalid documents (see :func:`decode`).
    """
    upscale = _check_upscale(upscale)
    if strict:
        _check_strict(llmage_data)
    doc = parse_document(llmage_data)
    rendered = [
        _render_frame(doc.width, doc.height, doc.palette, f, upscale, seed)
        for f in build_frames(doc)
    ]
    if output_path is not None:
        _save_animation(rendered, output_path, duration, loop, format)
    return rendered
