"""llmimg.textures — procedural noise, blur helpers and material textures."""

from __future__ import annotations

import math
from typing import Tuple

import numpy as np
from PIL import Image

__all__ = [
    "upsample_mask",
    "gaussian_blur",
    "make_texture",
    "make_material_texture",
]


def upsample_mask(mask: np.ndarray, W: int, H: int) -> np.ndarray:
    img = Image.fromarray(mask.astype(np.uint8) * 255).resize(
        (W, H), Image.BILINEAR
    )
    return np.asarray(img, dtype=np.float64) / 255.0


def _conv1d_axis(arr: np.ndarray, kernel: np.ndarray, axis: int) -> np.ndarray:
    n = len(kernel)
    p = n // 2
    if p == 0:
        return arr
    pads = [(0, 0)] * arr.ndim
    pads[axis] = (p, p)
    a = np.pad(arr, pads, mode="reflect")
    a = np.moveaxis(a, axis, -1)
    orig = a.shape
    flat = a.reshape(-1, orig[-1])
    out_len = orig[-1] - n + 1  # == original length along the axis
    out = np.empty((flat.shape[0], out_len), dtype=arr.dtype)
    for i in range(flat.shape[0]):
        out[i] = np.convolve(flat[i], kernel, mode="valid")
    out = out.reshape(orig[:-1] + (out_len,))
    return np.moveaxis(out, -1, axis)


def gaussian_blur(arr: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0:
        return arr
    r = max(1, int(math.ceil(sigma * 3)))
    ax = np.arange(-r, r + 1)
    kernel = np.exp(-(ax ** 2) / (2 * sigma * sigma))
    kernel /= kernel.sum()
    out = _conv1d_axis(arr, kernel, axis=0)
    out = _conv1d_axis(out, kernel, axis=1)
    return out


def _value_noise(rng, shape: Tuple[int, int], octaves: int = 4) -> np.ndarray:
    """Fractal value noise in ``[0, 1]`` via bilinear-upsampled lattices."""
    H, W = shape
    total = np.zeros(shape, dtype=np.float64)
    amp, max_amp = 1.0, 0.0
    freq = 1
    for _ in range(octaves):
        ch = max(2, H // freq)
        cw = max(2, W // freq)
        lattice = rng.random((ch, cw))
        lat_img = Image.fromarray((lattice * 255).astype(np.uint8)).resize(
            (W, H), Image.BILINEAR
        )
        total += amp * (np.asarray(lat_img, dtype=np.float64) / 255.0)
        max_amp += amp
        amp *= 0.5
        freq *= 2
    return total / max_amp


def make_texture(rng, shape: Tuple[int, int], lum: np.ndarray) -> np.ndarray:
    """Generic ``*`` grain: fractal noise + per-pixel grain (legacy 1.0)."""
    H, W = shape
    noise = _value_noise(rng, shape, octaves=4)
    grain = rng.normal(0.0, 1.0, shape)
    tex = 0.7 * noise + 0.3 * grain
    tex -= tex.mean()
    tex /= tex.std() + 1e-9

    norm_lum = lum / (lum.max() + 1e-9)
    amp = 10.0 + 55.0 * norm_lum  # brighter areas get stronger grain

    ch_gain = rng.uniform(0.85, 1.15, size=(1, 1, 3))
    return tex[..., None] * amp[..., None] * ch_gain


def _norm_field(field: np.ndarray) -> np.ndarray:
    field = field - field.mean()
    return field / (field.std() + 1e-9)


def _grass(rng, shape, norm_lum):
    fine = _value_noise(rng, shape, octaves=5)
    grain = rng.normal(0.0, 1.0, shape)
    tex = _norm_field(0.45 * fine + 0.55 * grain)
    amp = 18.0 + 30.0 * norm_lum
    tint = np.array([0.80, 1.20, 0.60])
    return tex[..., None] * amp[..., None] * tint


def _foliage(rng, shape, norm_lum):
    clumps = _value_noise(rng, shape, octaves=3)
    grain = rng.normal(0.0, 1.0, shape)
    tex = _norm_field(0.85 * clumps + 0.15 * grain)
    amp = 22.0 + 38.0 * norm_lum
    tint = np.array([0.82, 1.18, 0.72])
    return tex[..., None] * amp[..., None] * tint


def _water(rng, shape, norm_lum, upscale):
    H, W = shape
    ys = np.arange(H, dtype=np.float64)[:, None]
    xs = np.arange(W, dtype=np.float64)[None, :]
    cell = max(2.0, float(upscale) * 2.0)
    distort = _value_noise(rng, shape, octaves=2)
    phase = (math.pi / cell) * ys + 3.5 * distort + 0.35 * (xs / cell)
    waves = np.sin(phase) + 0.4 * np.sin(2.7 * phase + 0.1 * xs / cell)
    grain = rng.normal(0.0, 1.0, shape)
    tex = _norm_field(waves + 0.18 * grain)
    amp = 9.0 + 24.0 * norm_lum
    tint = np.array([0.75, 0.95, 1.28])
    return tex[..., None] * amp[..., None] * tint


def _brick(rng, shape, norm_lum, upscale):
    H, W = shape
    ys = np.arange(H, dtype=np.int64)[:, None]
    xs = np.arange(W, dtype=np.int64)[None, :]
    bh = max(2, int(upscale))
    bw = max(4, int(upscale) * 2)
    mt = max(1, int(upscale) // 4)
    row = ys // bh
    offset = (row % 2) * (bw // 2)
    bx = (xs + offset) % bw
    by = ys % bh
    mortar = (by < mt) | (bx < mt)
    col = (xs + offset) // bw
    bid = row * 131 + col * 17
    jitter = ((bid * 37) % 23).astype(np.float64) / 22.0 - 0.5
    inner = 0.25 + 0.45 * jitter + 0.20 * ((by - mt) / max(1, bh - mt))
    pat = np.where(mortar, -1.0, inner)
    grain = rng.normal(0.0, 1.0, shape)
    pat = pat + 0.06 * grain
    amp = 14.0 + 24.0 * norm_lum
    tint = np.array([1.10, 0.96, 0.86])
    return pat[..., None] * amp[..., None] * tint


def _sky(rng, shape, norm_lum):
    clouds = _value_noise(rng, shape, octaves=3)
    tex = _norm_field(clouds)
    amp = 8.0 + 20.0 * norm_lum
    tint = np.array([1.00, 1.00, 1.06])
    return tex[..., None] * amp[..., None] * tint


def make_material_texture(material: str, rng, shape: Tuple[int, int],
                          lum: np.ndarray, upscale: int) -> np.ndarray:
    """Procedural additive texture for a material letter (``g f w b s``)."""
    norm_lum = lum / (lum.max() + 1e-9)
    if material == "g":
        return _grass(rng, shape, norm_lum)
    if material == "f":
        return _foliage(rng, shape, norm_lum)
    if material == "w":
        return _water(rng, shape, norm_lum, upscale)
    if material == "b":
        return _brick(rng, shape, norm_lum, upscale)
    if material == "s":
        return _sky(rng, shape, norm_lum)
    return make_texture(rng, shape, lum)
