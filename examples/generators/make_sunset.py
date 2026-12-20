"""Create a sunset demo and a pretty multi-line ``img.llmage`` example.

Usage:
    python examples/generators/make_sunset.py

Writes ``img.llmage`` (human-readable, one grid row per line) and ``img.png``
(rendered result) into the repository root.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # prefer the checkout over an installed llmimg
    sys.path.insert(0, str(ROOT))

import llmimg

W = H = 512
HORIZON = 320
SUN_X, SUN_Y, SUN_R = 256.0, 242.0, 54.0


def _add_cloud(img, xx, yy, cx, cy, rx, ry, color, strength):
    q = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    alpha = np.clip(1.0 - q, 0.0, 1.0) ** 1.6 * strength
    img[:] = img * (1.0 - alpha[..., None]) + np.array(color) * alpha[..., None]


def _make_source() -> Image.Image:
    """A warm sunset over mountains and sea, with a sailboat and birds."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float64)
    t = yy / (H - 1)

    # --- sky gradient: night blue -> purple -> coral -> gold at the horizon ---
    stops = [
        (0.00, (18, 16, 48)),
        (0.18, (45, 30, 90)),
        (0.36, (110, 45, 115)),
        (0.50, (190, 70, 110)),
        (0.60, (245, 120, 90)),
        (HORIZON / H, (255, 175, 85)),
    ]
    sky = np.empty((H, W, 3), dtype=np.float64)
    for ch in range(3):
        sky[..., ch] = np.interp(
            t, [p for p, _ in stops], [c[ch] for _, c in stops]
        )
    img = sky.copy()

    # --- soft clouds (drawn before the sun, so the sun stays on top) ---
    _add_cloud(img, xx, yy, 95, 105, 80, 12, (95, 60, 115), 0.55)
    _add_cloud(img, xx, yy, 390, 75, 95, 14, (85, 55, 110), 0.45)
    _add_cloud(img, xx, yy, 300, 165, 70, 9, (170, 80, 125), 0.35)
    _add_cloud(img, xx, yy, 150, 200, 90, 8, (225, 115, 115), 0.30)

    # --- sun: warm glow + shaded disc ---
    d = np.sqrt((xx - SUN_X) ** 2 + (yy - SUN_Y) ** 2)
    glow = np.exp(-np.maximum(d - SUN_R, 0.0) / 55.0) * (d > SUN_R)
    img = img * (1.0 - 0.55 * glow[..., None]) + np.array(
        [255, 185, 95]
    ) * (0.55 * glow[..., None])

    disc = d <= SUN_R
    u = np.clip(d / SUN_R, 0.0, 1.0)
    sun_col = np.array([255, 245, 195]) * (1.0 - u[..., None]) + np.array(
        [255, 165, 65]
    ) * u[..., None]
    img[disc] = sun_col[disc]

    # --- three mountain silhouettes ---
    far = (
        282.0
        + 22.0 * np.sin(xx[0] / 90.0)
        + 9.0 * np.sin(xx[0] / 41.0 + 1.3)
        + 4.0 * np.sin(xx[0] / 19.0 + 0.7)
    )
    mid = (
        298.0
        + 16.0 * np.sin(xx[0] / 65.0 + 0.5)
        + 7.0 * np.sin(xx[0] / 27.0 + 2.0)
    )
    near = (
        311.0
        + 10.0 * np.sin(xx[0] / 50.0 + 2.1)
        + 5.0 * np.sin(xx[0] / 23.0 + 0.4)
    )
    img[(yy >= far[None, :]) & (yy < HORIZON)] = (105, 70, 125)
    img[(yy >= mid[None, :]) & (yy < HORIZON)] = (72, 48, 95)
    img[(yy >= near[None, :]) & (yy < HORIZON)] = (42, 30, 62)

    # --- sea: gradient + gentle ripples + broken sun reflection ---
    depth = yy[HORIZON:] - HORIZON
    wt = depth / (H - 1 - HORIZON)
    water = np.array([245, 135, 95]) * (1.0 - wt[..., None]) + np.array(
        [25, 22, 60]
    ) * wt[..., None]
    img[HORIZON:] = water
    img[HORIZON:] += (
        5.0
        * np.sin(depth * 0.22 + 1.5 * np.sin(xx[HORIZON:] * 0.018))
    )[..., None]

    halfw = 6.0 + depth * 0.14 + 3.0 * np.sin(depth * 0.09 + 1.0)
    halfw = np.maximum(halfw, 2.0)
    dx = np.abs(xx[HORIZON:] - SUN_X)
    edge = np.clip(1.0 - (dx / halfw) ** 2, 0.0, 1.0)
    patch = 0.5 + 0.5 * np.sin(
        depth * 0.55 + np.sin(xx[HORIZON:] * 0.06) * 2.0
    )
    alpha = 0.75 * np.exp(-depth / 260.0) * edge * patch
    refl_mask = edge > 0.02
    region = img[HORIZON:]
    region[refl_mask] = region[refl_mask] * (
        1.0 - alpha[refl_mask][:, None]
    ) + np.array([255, 205, 120]) * alpha[refl_mask][:, None]

    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(out)

    # --- birds ---
    for bx, by in [(120, 120), (150, 105), (390, 130), (420, 118), (210, 85)]:
        draw.line(
            [(bx - 7, by), (bx, by - 4), (bx + 7, by)],
            fill=(30, 22, 45),
            width=2,
        )

    # --- sailboat ---
    draw.polygon(
        [(372, 402), (428, 402), (418, 416), (382, 416)], fill=(28, 22, 38)
    )
    draw.rectangle([398, 352, 401, 402], fill=(28, 22, 38))
    draw.polygon([(402, 356), (402, 398), (432, 398)], fill=(245, 235, 215))
    draw.polygon([(398, 352), (398, 342), (386, 347)], fill=(230, 90, 80))

    # --- a few stars in the upper sky ---
    rng = np.random.default_rng(7)
    for _ in range(14):
        draw.point(
            (int(rng.integers(0, W)), int(rng.integers(0, 70))),
            fill=(255, 255, 255),
        )
    return out


def _pretty(compact: str) -> str:
    """Reflow a one-line .llmage string into a readable multi-line file."""
    s, p, d = compact.split("|", 2)
    pal = p[2:] if p.startswith("P:") else p
    items = [item.strip() for item in pal.split(",") if item.strip()]
    pal_lines = []
    for i in range(0, len(items), 4):
        chunk = ", ".join(items[i : i + 4])
        if i + 4 < len(items):
            chunk += ","
        pal_lines.append("    " + chunk)

    rows = d.split("/")
    row_lines = []
    for i, row in enumerate(rows):
        runs = [r.strip() for r in row.split(",") if r.strip()]
        chunks = []
        for j in range(0, len(runs), 10):
            chunks.append(", ".join(runs[j : j + 10]))
        body = ",\n        ".join(chunks)
        row_lines.append("    " + body + (" /" if i < len(rows) - 1 else ""))

    return (
        f"{s}\n"
        "| P:\n" + "\n".join(pal_lines) + "\n"
        "| D:\n" + "\n".join(row_lines) + "\n"
    )


def build(out_dir: str | Path | None = None) -> str:
    """Build the sunset demo; returns the pretty multi-line .llmage text."""
    out = Path(out_dir) if out_dir is not None else ROOT
    out.mkdir(parents=True, exist_ok=True)

    compact = llmimg.encode(_make_source(), size=(W, H), colors=40)
    pretty = _pretty(compact)
    (out / "img.llmage").write_text(pretty, encoding="utf-8")

    img = llmimg.decode(pretty, upscale=1, output_path=out / "img.png", seed=7)
    ref = llmimg.decode(compact, upscale=1, output_path=None, seed=7)
    assert np.array_equal(
        np.asarray(img), np.asarray(ref)
    ), "pretty format changed the pixels"
    return pretty


if __name__ == "__main__":
    text = build()
    print(
        f"img.llmage: {len(text)} chars, {text.count(chr(10))} lines "
        f"-> img.png ({W}x{H})"
    )
