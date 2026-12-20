"""llmimg.encoder — image → .llmage text.

Converts a raster image into a compact, LLM-readable text format::

    S:<w>x<h>|P:<a>=#rrggbb,...|<RLE rows>

Pipeline:
    1. resize to a small grid (size),
    2. quantize colours to a small adaptive palette (colors),
    3. classify each pixel as textured (*), smooth-gradient (~) or flat,
    4. RLE-compress every row with the chosen modifiers.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image

__all__ = ["encode"]

MAX_COLORS = 52  # a-z + A-Z

LETTERS = tuple(chr(c) for c in range(ord("a"), ord("z") + 1)) + tuple(
    chr(c) for c in range(ord("A"), ord("Z") + 1)
)


def _rgb_to_hex(rgb) -> str:
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    return f"#{r:02x}{g:02x}{b:02x}"


def _as_rgb(image: Union[str, Path, Image.Image]) -> Image.Image:
    if not isinstance(image, Image.Image):
        image = Image.open(image)
    if image.mode != "RGB":
        image = image.convert("RGB")
    return image


def _quantize(arr: np.ndarray, colors: int):
    """Return ``(labels, palette)`` where labels is HxW int64 and palette
    is a list of ``(r, g, b)`` tuples of length ``colors``."""
    img = Image.fromarray(arr)
    try:
        q = img.quantize(
            colors=colors,
            method=Image.Quantize.MEDIANCUT,
            dither=Image.Dither.NONE,
        )
    except AttributeError:  # older Pillow releases
        q = img.quantize(
            colors=colors,
            method=Image.MEDIANCUT,
            dither=Image.DITHER_NONE,
        )

    raw = q.getpalette() or []
    palette = [
        (int(raw[i * 3]), int(raw[i * 3 + 1]), int(raw[i * 3 + 2]))
        for i in range(len(raw) // 3)
    ]
    if not palette:
        palette = [(0, 0, 0)]
    # Pillow may return a palette shorter than ``colors`` when the image has
    # fewer distinct colours; pad it so label indexing never goes out of range.
    if len(palette) < colors:
        palette.extend([palette[-1]] * (colors - len(palette)))

    labels = np.asarray(q, dtype=np.int64)
    labels = np.clip(labels, 0, len(palette) - 1)
    return labels, palette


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


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def encode(image_path: Union[str, Path, Image.Image],
           size=(64, 64),
           colors: int = 16,
           save_to: Optional[Union[str, Path]] = None) -> str:
    """Encode an image into the .llmage text format.

    Args:
        image_path: path to an image file or an already opened PIL.Image.
        size: output grid ``(width, height)`` (default 64×64 = 4096 px).
        colors: number of palette colours (1..52, default 16).
        save_to: optional path to write the resulting text to.

    Returns:
        The .llmage string, e.g.
        ``S:64x64|P:a=#87ceeb,...|16a/...``
    """
    img = _as_rgb(image_path)

    w, h = int(size[0]), int(size[1])
    if w <= 0 or h <= 0:
        raise ValueError("size must contain two positive integers")
    if colors < 1 or colors > MAX_COLORS:
        raise ValueError(f"colors must be in [1, {MAX_COLORS}]")

    img = img.resize((w, h), Image.LANCZOS)
    arr = np.asarray(img, dtype=np.uint8)

    # --- color quantization ---
    labels, palette = _quantize(arr, colors)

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

    out = f"S:{w}x{h}|P:{pal_str}|{data}"

    if save_to is not None:
        Path(save_to).write_text(out, encoding="utf-8")

    return out
