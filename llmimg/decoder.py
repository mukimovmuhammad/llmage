"""llmimg.decoder — .llmage text → image.

The parser is deliberately tolerant: it repairs the most common LLM
"hallucinations" (unknown colour letters, wrong row widths, extra spaces,
reversed run tokens, glued runs without commas) instead of crashing.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Optional, Tuple, Union

import numpy as np
from PIL import Image

__all__ = ["decode", "LlmageParseError"]

TOKEN_RE = re.compile(r"(\d+)([a-zA-Z])([*~]?)")
REV_TOKEN_RE = re.compile(r"([a-zA-Z])(\d+)([*~]?)")
SIZE_RE = re.compile(r"^S:\s*(\d+)\s*x\s*(\d+)\s*$")
HEX_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

MAX_GRID = 4096  # guard against absurd hallucinated sizes


class LlmageParseError(ValueError):
    """Raised when the .llmage payload cannot be parsed."""


def _hex_to_rgb(value: str) -> Tuple[int, int, int]:
    s = value.lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


# --------------------------------------------------------------------------
# Tolerant parser
# --------------------------------------------------------------------------

def _parse(text: Union[str, bytes, Path]) -> Tuple[int, int, dict, str]:
    if isinstance(text, bytes):
        text = text.decode("utf-8")
    text = str(text).strip().lstrip("\ufeff")

    # allow passing a path to a .llmage file
    try:
        if Path(text).is_file():
            text = Path(text).read_text(encoding="utf-8")
    except OSError:
        pass

    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        raise LlmageParseError("expected three '|'-separated sections: S|P|D")

    m = SIZE_RE.match(parts[0])
    if not m:
        raise LlmageParseError(f"invalid SIZE section: {parts[0]!r}")
    w, h = int(m.group(1)), int(m.group(2))
    if not (1 <= w <= MAX_GRID and 1 <= h <= MAX_GRID):
        raise LlmageParseError(f"unsupported size {w}x{h}")

    palette = {}
    pal_section = parts[1]
    if pal_section[:2].lower() == "p:":
        pal_section = pal_section[2:]
    for item in pal_section.split(","):
        item = item.strip()
        if "=" not in item:
            continue  # tolerate junk tokens
        letter, _, color = item.partition("=")
        letter = letter.strip()
        color = color.strip()
        if len(letter) != 1 or not letter.isalpha():
            continue
        if not HEX_RE.match(color):
            continue
        palette[letter] = _hex_to_rgb(color)

    if not palette:
        raise LlmageParseError("palette is empty or malformed")

    data = "|".join(parts[2:])
    return w, h, palette, data


def _iter_runs(row: str):
    """Yield ``(count, letter, modifier)`` triples from left to right.

    Normal runs ``<count><letter>[modifier]`` are matched first, so runs
    written back-to-back (``4a8c4a``) decode correctly. Only when a position
    does not start with a normal run is a reversed token ``<letter><count>``
    accepted as a repair. Everything else is skipped as junk.

    Do NOT normalize whole rows up-front with a regex (``a4`` → ``4a``):
    that corrupts the boundary of two glued runs (``5a6c`` → ``6a``) and
    collapses the row into a single colour.
    """
    pos, n = 0, len(row)
    while pos < n:
        m = TOKEN_RE.match(row, pos)
        if m:
            yield int(m.group(1)), m.group(2), m.group(3)
            pos = m.end()
            continue
        m = REV_TOKEN_RE.match(row, pos)
        if m:
            yield int(m.group(2)), m.group(1), m.group(3)
            pos = m.end()
            continue
        pos += 1


def _build_grid(w: int, h: int, palette: dict, data: str):
    letters = list(palette)
    letter_idx = {lt: i for i, lt in enumerate(letters)}

    # colour used for unknown letters: nearest palette colour to mid-grey
    fallback = min(
        letters, key=lambda lt: sum((c - 128) ** 2 for c in palette[lt])
    )
    fb_idx = letter_idx[fallback]

    grid = np.zeros((h, w), dtype=np.int64)
    star = np.zeros((h, w), dtype=bool)
    tilde = np.zeros((h, w), dtype=bool)

    rows = data.split("/")
    prev = [fb_idx] * w
    for y in range(h):
        row = rows[y] if y < len(rows) else ""
        line, line_star, line_tilde = [], [], []
        for n, lt, mod in _iter_runs(row):
            if n <= 0:
                n = 1
            idx = letter_idx.get(lt, fb_idx)
            flag = mod or ""
            line.extend([idx] * n)
            line_star.extend([flag == "*"] * n)
            line_tilde.extend([flag == "~"] * n)

        # fix the row width (trim or pad) — no crash on 63/65 pixels
        if len(line) > w:
            line = line[:w]
            line_star = line_star[:w]
            line_tilde = line_tilde[:w]
        else:
            pad = w - len(line)
            if line:
                last, ls, lt2 = line[-1], line_star[-1], line_tilde[-1]
            else:
                last, ls, lt2 = (prev[0] if prev else fb_idx), False, False
            line.extend([last] * pad)
            line_star.extend([ls] * pad)
            line_tilde.extend([lt2] * pad)

        grid[y] = np.asarray(line, dtype=np.int64)
        star[y] = np.asarray(line_star, dtype=bool)
        tilde[y] = np.asarray(line_tilde, dtype=bool)
        prev = line

    return grid, star, tilde


# --------------------------------------------------------------------------
# Procedural renderer
# --------------------------------------------------------------------------

def _upsample_mask(mask: np.ndarray, W: int, H: int) -> np.ndarray:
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


def _gaussian_blur(arr: np.ndarray, sigma: float) -> np.ndarray:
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


def _make_texture(rng, shape: Tuple[int, int], lum: np.ndarray) -> np.ndarray:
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


# --------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------

def decode(llmage_data: Union[str, bytes, Path],
           upscale: int = 8,
           output_path: Optional[Union[str, Path]] = "result.png",
           seed: Optional[int] = None) -> Image.Image:
    """Decode a .llmage string (or file path) back into a PIL.Image.

    Args:
        llmage_data: the .llmage text, raw bytes, or a path to a file.
        upscale: how many times to enlarge the base grid (default 8,
            e.g. 64×64 → 512×512).
        output_path: optional file to save the result to (default
            ``result.png``; pass ``None`` to skip saving).
        seed: optional RNG seed for the procedural texture. Pass the same
            seed to get identical renders; ``None`` (default) is random.

    Returns:
        A PIL.Image.
    """
    upscale = int(upscale)
    if upscale < 1:
        raise ValueError("upscale must be >= 1")

    w, h, palette, data = _parse(llmage_data)
    grid, star, tilde = _build_grid(w, h, palette, data)

    letters = list(palette)
    rgb = np.array([palette[lt] for lt in letters], dtype=np.float64)
    base_small = rgb[grid]  # h × w × 3

    W, H = w * upscale, h * upscale
    base_img = Image.fromarray(base_small.astype(np.uint8)).resize(
        (W, H), Image.BICUBIC
    )
    base = np.asarray(base_img, dtype=np.float64)

    star_w = _upsample_mask(star, W, H)
    tilde_w = _upsample_mask(tilde, W, H)

    out = base

    # --- smooth-gradient regions (~): soften and blend edges ---
    if tilde_w.max() > 0:
        sigma = max(1.0, upscale * 0.2)
        smooth = _gaussian_blur(base, sigma)
        out = base + (smooth - base) * tilde_w[..., None]

    # --- textured regions (*): procedural grain / noise ---
    if star_w.max() > 0:
        lum = 0.299 * base[..., 0] + 0.587 * base[..., 1] + 0.114 * base[..., 2]
        rng = np.random.default_rng(seed)
        tex = _make_texture(rng, (H, W), lum)
        out = out + tex * star_w[..., None]

    out = np.clip(out, 0, 255)
    result = Image.fromarray(out.astype(np.uint8))

    if output_path is not None:
        result.save(output_path)

    return result
