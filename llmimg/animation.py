"""llmimg.animation — encode animated images to shared-palette .llmage."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Union

import numpy as np
from PIL import Image, ImageSequence

from .encoder import (
    LETTERS,
    MAX_COLORS,
    _as_rgb,
    _classify,
    _rgb_to_hex,
    _rle_rows,
)
from .macros import apply_macros
from .quantize import DITHERS, QUANTIZERS, quantize

__all__ = ["encode_animation"]


def _load_frames(source) -> List[Image.Image]:
    """Load RGB frames from an animated file, a PIL image or an iterable."""
    if isinstance(source, Image.Image):
        if getattr(source, "n_frames", 1) > 1:
            return [frame.convert("RGB") for frame in ImageSequence.Iterator(source)]
        return [source.convert("RGB")]
    if isinstance(source, (str, Path)):
        with Image.open(source) as im:
            if getattr(im, "n_frames", 1) > 1:
                return [
                    frame.convert("RGB") for frame in ImageSequence.Iterator(im)
                ]
            return [im.convert("RGB")]
    frames: List[Image.Image] = []
    for item in source:
        frames.append(_as_rgb(item).copy())
    if not frames:
        raise ValueError("encode_animation needs at least one frame")
    return frames


def encode_animation(source,
                     size=(64, 64),
                     colors: int = 16,
                     save_to: Optional[Union[str, Path]] = None,
                     dither: str = "none",
                     quantizer: str = "mediancut",
                     seed: int = 0,
                     macros: bool = False) -> str:
    """Encode an animation into a single shared-palette .llmage document.

    Args:
        source: animated GIF/WebP path, a PIL image with multiple frames, or
            an iterable of image paths / ``PIL.Image`` frames.
        size: base grid ``(width, height)`` (same for every frame).
        colors: shared palette size (1..52).
        save_to: optional path to write the resulting text to.
        dither, quantizer, seed: quantization options (see ``encode``).
        macros: run automatic macro extraction on the result.

    Returns:
        ``S:WxH|P:...|frame1;frame2;...`` (frames are ``h`` rows joined by
        ``/``).
    """
    frames = _load_frames(source)
    w, h = int(size[0]), int(size[1])
    if w <= 0 or h <= 0:
        raise ValueError("size must contain two positive integers")
    if colors < 1 or colors > MAX_COLORS:
        raise ValueError(f"colors must be in [1, {MAX_COLORS}]")
    if dither not in DITHERS:
        raise ValueError(f"dither must be one of {DITHERS}")
    if quantizer not in QUANTIZERS:
        raise ValueError(f"quantizer must be one of {QUANTIZERS}")

    grids: List[np.ndarray] = []
    for frame in frames:
        small = frame.resize((w, h), Image.LANCZOS)
        grids.append(np.asarray(small, dtype=np.uint8))
    stack = np.concatenate(grids, axis=0)  # (n*h, w, 3)
    labels, palette = quantize(
        stack, colors, quantizer=quantizer, dither=dither, seed=seed
    )
    labels = labels.reshape(len(grids), h, w)

    used = np.unique(labels)
    remap = np.zeros(int(labels.max()) + 1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    labels = remap[labels]
    used_palette = [palette[int(i)] for i in used]

    frame_texts = []
    for t in range(len(grids)):
        arr = grids[t]
        lum = (
            0.299 * arr[..., 0].astype(np.float64)
            + 0.587 * arr[..., 1].astype(np.float64)
            + 0.114 * arr[..., 2].astype(np.float64)
        )
        star, tilde = _classify(lum)
        frame_texts.append(_rle_rows(labels[t], star, tilde))

    pal_str = ",".join(
        f"{LETTERS[i]}={_rgb_to_hex(c)}" for i, c in enumerate(used_palette)
    )
    text = f"S:{w}x{h}|P:{pal_str}|{';'.join(frame_texts)}"
    if macros:
        text = apply_macros(text)
    if save_to is not None:
        Path(save_to).write_text(text, encoding="utf-8")
    return text
