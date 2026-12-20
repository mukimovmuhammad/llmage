"""llmimg.quantize — palette quantization and dithering."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np
from PIL import Image

__all__ = ["quantize", "QUANTIZERS", "DITHERS"]

QUANTIZERS = ("mediancut", "kmeans", "octree")
DITHERS = ("none", "floyd")


def _pillow_quantize(arr: np.ndarray, colors: int, method):
    img = Image.fromarray(arr)
    try:
        q = img.quantize(colors=colors, method=method, dither=Image.Dither.NONE)
    except AttributeError:  # older Pillow releases
        q = img.quantize(colors=colors, method=method, dither=Image.DITHER_NONE)

    raw = q.getpalette() or []
    palette = [
        (int(raw[i * 3]), int(raw[i * 3 + 1]), int(raw[i * 3 + 2]))
        for i in range(len(raw) // 3)
    ]
    if not palette:
        palette = [(0, 0, 0)]
    # Pillow may return a shorter palette than requested for low-colour images.
    if len(palette) < colors:
        palette.extend([palette[-1]] * (colors - len(palette)))
    labels = np.asarray(q, dtype=np.int64)
    labels = np.clip(labels, 0, len(palette) - 1)
    return labels, palette


def _kmeans_pp(arr: np.ndarray, colors: int, seed: int):
    """Deterministic k-means++ palette on an RGB array of shape (h, w, 3)."""
    pixels = arr.reshape(-1, 3).astype(np.float64)
    n = pixels.shape[0]
    rng = np.random.default_rng(seed)
    centers = np.empty((colors, 3), dtype=np.float64)
    centers[0] = pixels[int(rng.integers(n))]
    d2 = ((pixels - centers[0]) ** 2).sum(axis=1)
    for i in range(1, colors):
        total = float(d2.sum())
        if total <= 0.0:
            centers[i] = pixels[int(rng.integers(n))]
        else:
            idx = int(rng.choice(n, p=d2 / total))
            centers[i] = pixels[idx]
        d2 = np.minimum(d2, ((pixels - centers[i]) ** 2).sum(axis=1))

    for _ in range(12):
        dist = ((pixels[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        labels = dist.argmin(axis=1)
        new = centers.copy()
        for j in range(colors):
            mask = labels == j
            if mask.any():
                new[j] = pixels[mask].mean(axis=0)
        converged = np.allclose(new, centers, atol=0.25)
        centers = new
        if converged:
            break

    palette: List[Tuple[int, int, int]] = []
    for c in centers:
        palette.append(tuple(int(min(255, max(0, round(float(v))))) for v in c))
    return palette


def _assign_labels(arr: np.ndarray, palette) -> np.ndarray:
    pixels = arr.reshape(-1, 3).astype(np.float64)
    pal = np.asarray(palette[:256], dtype=np.float64)
    out = np.empty(pixels.shape[0], dtype=np.int64)
    step = 65536
    for start in range(0, len(pixels), step):
        chunk = pixels[start : start + step]
        dist = ((chunk[:, None, :] - pal[None, :, :]) ** 2).sum(axis=2)
        out[start : start + step] = dist.argmin(axis=1)
    return out.reshape(arr.shape[:2])


def _floyd_labels(arr: np.ndarray, palette) -> np.ndarray:
    """Map pixels to a fixed palette with Floyd–Steinberg error diffusion."""
    pal = list(palette[:256]) or [(0, 0, 0)]
    flat = [int(v) for c in pal for v in c[:3]]
    last = flat[-3:]
    while len(flat) < 768:
        flat += last  # unused slots repeat the last colour, never fake black
    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(flat[:768])
    img = Image.fromarray(arr)
    try:
        q = img.quantize(palette=pal_img, dither=Image.Dither.FLOYDSTEINBERG)
    except AttributeError:  # older Pillow releases
        q = img.quantize(palette=pal_img, dither=Image.DITHER_FLOYDSTEINBERG)
    labels = np.asarray(q, dtype=np.int64)
    return np.minimum(labels, len(pal) - 1)


def quantize(arr: np.ndarray, colors: int, quantizer: str = "mediancut",
             dither: str = "none", seed: int = 0):
    """Quantize an RGB uint8 array.

    Args:
        arr: ``(h, w, 3)`` uint8 array.
        colors: requested palette size (1..52).
        quantizer: ``mediancut`` (fast, default), ``kmeans`` (k-means++)
            or ``octree``.
        dither: ``none`` (default) or ``floyd`` (Floyd–Steinberg).
        seed: RNG seed for k-means++ (results are reproducible).

    Returns:
        ``(labels, palette)`` — labels is ``(h, w)`` int64, palette is a list
        of ``(r, g, b)`` tuples.
    """
    if quantizer not in QUANTIZERS:
        raise ValueError(f"quantizer must be one of {QUANTIZERS}")
    if dither not in DITHERS:
        raise ValueError(f"dither must be one of {DITHERS}")

    if quantizer == "kmeans":
        palette = _kmeans_pp(arr, colors, seed)
        labels = _assign_labels(arr, palette) if dither == "none" else _floyd_labels(arr, palette)
        return labels, palette

    method = (
        Image.Quantize.FASTOCTREE if quantizer == "octree" else Image.Quantize.MEDIANCUT
    )
    labels, palette = _pillow_quantize(arr, colors, method)
    if dither == "floyd":
        labels = _floyd_labels(arr, palette)
    return labels, palette
