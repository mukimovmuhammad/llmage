"""llmimg.encoder — image → .llmage text.

Converts a raster image into a compact, LLM-readable text format::

    S:<w>x<h>|P:<a>=#rrggbb,...|<RLE rows>

Pipeline:
    1. resize to a small grid (size),
    2. quantize colours to a small adaptive palette (colors),
    3. classify each pixel as textured (*), smooth-gradient (~) or flat,
    4. RLE-compress every row with the chosen modifiers.

With ``max_chars=...`` the encoder searches smaller grids and palettes until
the result fits the character budget (default ``size`` is the upper bound).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

from .macros import apply_macros
from .quantize import DITHERS, QUANTIZERS, quantize

__all__ = ["encode"]

MAX_COLORS = 52  # a-z + A-Z

LETTERS = tuple(chr(c) for c in range(ord("a"), ord("z") + 1)) + tuple(
    chr(c) for c in range(ord("A"), ord("Z") + 1)
)

# Budget fitting: from most detail to smallest fallback.
_FIT_SCALES = (1.0, 0.75, 0.5, 0.375, 0.25, 0.1875, 0.125, 0.09375, 0.0625, 0.03125)
_FIT_PALETTES = (16, 12, 8, 6, 4, 3, 2, 1)
_REF_SIZE = 48  # fixed reference size for scoring budget candidates


def _rgb_to_hex(rgb) -> str:
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    return f"#{r:02x}{g:02x}{b:02x}"


def _as_rgb(image: Union[str, Path, Image.Image]) -> Image.Image:
    if not isinstance(image, Image.Image):
        image = Image.open(image)
    if image.mode != "RGB":
        image = image.convert("RGB")
    return image


# --------------------------------------------------------------------------
# Detail classification
# --------------------------------------------------------------------------

def _local_std_gray(gray: np.ndarray, k: int) -> np.ndarray:
    """Local standard deviation over k×k windows (same shape as input)."""
    p = k // 2
    g = np.pad(gray, p, mode="edge")
    win = sliding_window_view(g, (k, k))
    return win.std(axis=(-2, -1))


def _local_grad_max(gray: np.ndarray, k: int) -> np.ndarray:
    """Max absolute difference between window centre and any neighbour."""
    p = k // 2
    g = np.pad(gray, p, mode="edge")
    win = sliding_window_view(g, (k, k))
    center = win[..., p, p][..., None, None]
    return np.abs(win - center).max(axis=(-2, -1))


def _classify(lum: np.ndarray,
              t_star: float = 12.0,
              t_tilde: float = 7.0,
              t_grad: float = 1.0,
              max_grad: float = 64.0):
    """Return ``(star, tilde)`` boolean masks.

    * ``star``   — high local variance → organic texture (foliage, bark…).
    * ``tilde``  — low variance but a gentle tonal transition → smooth
      gradient (sky, water, shadows).
    """
    star = _local_std_gray(lum, 3) >= t_star
    std5 = _local_std_gray(lum, 5)
    grad5 = _local_grad_max(lum, 5)
    tilde = (~star) & (std5 <= t_tilde) & (grad5 >= t_grad) & (grad5 <= max_grad)
    return star, tilde


def _rle_rows(labels: np.ndarray, star: np.ndarray, tilde: np.ndarray) -> str:
    h, w = labels.shape
    classes = np.where(star, -1, np.where(tilde, 1, 0))
    rows = []
    for y in range(h):
        toks = []
        x = 0
        while x < w:
            lab = int(labels[y, x])
            x0 = x
            while x < w and int(labels[y, x]) == lab:
                x += 1
            n = x - x0

            seg = classes[y, x0:x]
            star_cnt = int((seg == -1).sum())
            tilde_cnt = int((seg == 1).sum())

            tok = f"{n}{LETTERS[lab]}"
            if star_cnt >= seg.size * 0.5:
                tok += "*"
            elif tilde_cnt >= seg.size * 0.5:
                tok += "~"
            toks.append(tok)
        # Comma-separated runs are unambiguous for any decoder version.
        rows.append(",".join(toks))
    return "/".join(rows)


def _encode_parts(img: Image.Image, w: int, h: int, colors: int,
                  quantizer: str = "mediancut", dither: str = "none",
                  seed: int = 0):
    """Encode at a fixed grid/palette; also return the plain RGB grid."""
    small = img.resize((w, h), Image.LANCZOS)
    arr = np.asarray(small, dtype=np.uint8)

    # --- color quantization ---
    labels, palette = quantize(arr, colors, quantizer=quantizer, dither=dither, seed=seed)

    # Keep only colours that actually occur, then renumber letters so the
    # palette string contains no unused entries.
    used = np.unique(labels)
    remap = np.zeros(int(labels.max()) + 1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    labels = remap[labels]
    used_palette = [palette[i] for i in used]

    # --- detail classification (on luminance of the unquantized grid) ---
    lum = (
        0.299 * arr[..., 0].astype(np.float64)
        + 0.587 * arr[..., 1].astype(np.float64)
        + 0.114 * arr[..., 2].astype(np.float64)
    )
    star, tilde = _classify(lum)

    data = _rle_rows(labels, star, tilde)
    pal_str = ",".join(
        f"{LETTERS[i]}={_rgb_to_hex(c)}" for i, c in enumerate(used_palette)
    )
    text = f"S:{w}x{h}|P:{pal_str}|{data}"
    rgb_small = np.asarray(used_palette, dtype=np.uint8)[labels]
    return text, rgb_small


def _quality_score(rgb_small: np.ndarray, ref_arr: np.ndarray) -> float:
    """Higher is better: negative MSE of a bilinear upscale vs the reference."""
    up = Image.fromarray(rgb_small).resize((_REF_SIZE, _REF_SIZE), Image.BILINEAR)
    diff = np.asarray(up, dtype=np.float64) - ref_arr
    return -float(np.mean(diff * diff))


def _grid_candidates(size):
    w0, h0 = size
    out, seen = [], set()
    for scale in _FIT_SCALES:
        w = max(min(w0, 2), int(round(w0 * scale)))
        h = max(min(h0, 2), int(round(h0 * scale)))
        if (w, h) not in seen:
            seen.add((w, h))
            out.append((w, h))
    return out


def _palette_candidates(colors: int):
    vals = {min(colors, c) for c in _FIT_PALETTES}
    vals.add(colors)
    return sorted((v for v in vals if 1 <= v <= colors), reverse=True)


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def encode(image_path: Union[str, Path, Image.Image],
           size=(64, 64),
           colors: int = 16,
           save_to: Optional[Union[str, Path]] = None,
           max_chars: Optional[int] = None,
           dither: str = "none",
           quantizer: str = "mediancut",
           seed: int = 0,
           macros: bool = False) -> str:
    """Encode an image into the .llmage text format.

    Args:
        image_path: path to an image file or an already opened PIL.Image.
        size: maximum grid ``(width, height)`` (default 64×64 = 4096 px).
        colors: maximum palette size (1..52, default 16).
        save_to: optional path to write the resulting text to.
        max_chars: optional character budget. When set, the encoder tries
            progressively smaller grids (preserving ``size`` aspect ratio) and
            palettes and returns the most detailed result that fits.
        dither: ``none`` (default) or ``floyd`` (Floyd–Steinberg).
        quantizer: ``mediancut`` (default), ``kmeans`` (k-means++) or ``octree``.
        seed: RNG seed for the k-means++ initialisation (reproducible).
        macros: when True, extract repeated run sequences into an ``R:`` macro
            section (``@name`` / ``N@name``) if that shortens the output.

    Returns:
        The .llmage string, e.g.
        ``S:64x64|P:a=#87ceeb,...|16a,...``
    """
    img = _as_rgb(image_path)

    w, h = int(size[0]), int(size[1])
    if w <= 0 or h <= 0:
        raise ValueError("size must contain two positive integers")
    if colors < 1 or colors > MAX_COLORS:
        raise ValueError(f"colors must be in [1, {MAX_COLORS}]")
    if max_chars is not None:
        max_chars = int(max_chars)
        if max_chars < 1:
            raise ValueError("max_chars must be >= 1")
    if dither not in DITHERS:
        raise ValueError(f"dither must be one of {DITHERS}")
    if quantizer not in QUANTIZERS:
        raise ValueError(f"quantizer must be one of {QUANTIZERS}")

    opts = dict(quantizer=quantizer, dither=dither, seed=seed)
    if max_chars is None:
        out, _ = _encode_parts(img, w, h, colors, **opts)
    else:
        ref_arr = np.asarray(
            img.resize((_REF_SIZE, _REF_SIZE), Image.LANCZOS), dtype=np.float64
        )
        out = None
        best_score = None
        smallest = None
        for gw, gh in _grid_candidates((w, h)):
            for c in _palette_candidates(colors):
                candidate, rgb_small = _encode_parts(img, gw, gh, c, **opts)
                if smallest is None or len(candidate) < len(smallest):
                    smallest = candidate
                if len(candidate) <= max_chars:
                    score = _quality_score(rgb_small, ref_arr)
                    if best_score is None or score > best_score + 1e-9:
                        best_score, out = score, candidate
                    break  # richer palettes on this grid will not fit
        if out is None:
            raise ValueError(
                f"cannot fit .llmage into max_chars={max_chars} "
                f"(smallest attempt: {len(smallest)} chars)"
            )

    if macros:
        with_macros = apply_macros(out)
        if max_chars is None or len(with_macros) <= max_chars:
            out = with_macros

    if save_to is not None:
        Path(save_to).write_text(out, encoding="utf-8")

    return out
