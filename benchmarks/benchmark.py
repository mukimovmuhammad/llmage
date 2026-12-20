"""Benchmark .llmage (character budget) against JPEG and WebP (byte budget).

Usage:
    python benchmarks/benchmark.py [image] [--budgets 1000,2000,4000] [--json]

For every budget the script encodes the image three ways:
- `.llmage` text, fitted with ``llmimg.encode(..., max_chars=budget)``;
- JPEG and WebP, binary-searching the highest quality that fits ``budget`` bytes.

Then it renders/decodes each result back to RGB and compares it with the
original using PSNR and SSIM (``llmimg.compare``).
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import llmimg  # noqa: E402


def demo_image(w: int = 256, h: int = 256) -> Image.Image:
    """Synthetic photo-like landscape for benchmarking without an input file."""
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        draw.line(
            [(0, y), (w, y)],
            fill=(int(60 + 170 * t), int(110 + 90 * t), int(215 - 70 * t)),
        )
    p = w * 0.16
    draw.ellipse(
        [w * 0.60, h * 0.09, w * 0.60 + p, h * 0.09 + p], fill=(255, 234, 150)
    )
    draw.polygon([(0, h * 0.62), (w * 0.34, h * 0.38), (w * 0.68, h * 0.62)], fill=(86, 120, 96))
    draw.polygon([(w * 0.30, h * 0.64), (w * 0.68, h * 0.44), (w, h * 0.64)], fill=(64, 98, 76))
    top = int(h * 0.63)
    draw.rectangle([0, top, w, h], fill=(70, 140, 60))
    arr = np.asarray(img).astype(np.int16)
    noise = np.random.default_rng(5).integers(-18, 19, (h - top, w, 3))
    arr[top:] = np.clip(arr[top:] + noise, 0, 255)
    return Image.fromarray(arr.astype(np.uint8))


def _encode_binary(img: Image.Image, fmt: str, quality: int) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.save(buf, "JPEG", quality=quality, optimize=True)
    else:
        img.save(buf, "WEBP", quality=quality, method=4)
    return buf.getvalue()


def match_binary(img: Image.Image, fmt: str, budget: int):
    """Highest quality whose encoded size fits ``budget`` bytes."""
    best, best_q = None, 1
    lo, hi = 1, 95
    while lo <= hi:
        mid = (lo + hi) // 2
        data = _encode_binary(img, fmt, mid)
        if len(data) <= budget:
            best, best_q = data, mid
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        best = _encode_binary(img, fmt, 1)
    decoded = Image.open(io.BytesIO(best)).convert("RGB")
    return len(best), decoded, best_q


def _grid_for(img: Image.Image, max_side: int) -> tuple[int, int]:
    scale = min(1.0, max_side / max(img.size))
    return (max(4, round(img.width * scale)), max(4, round(img.height * scale)))


def benchmark_image(img: Image.Image, budgets=(1000, 2000, 4000),
                    max_side: int = 96, seed: int = 7) -> list[dict]:
    """Return one result row per (budget, format)."""
    img = img.convert("RGB")
    grid = _grid_for(img, max_side)
    rows: list[dict] = []
    for budget in budgets:
        text = llmimg.encode(img, size=grid, colors=16, max_chars=budget)
        header = text.split("|", 1)[0]
        gw, gh = (int(v) for v in header[2:].split("x"))
        colours = text.split("|")[1].count(",") + 1
        upscale = max(1, round(img.width / gw))
        decoded = llmimg.decode(text, upscale=upscale, output_path=None, seed=seed)
        q = llmimg.compare(img, decoded)
        rows.append({
            "budget": budget, "format": "llmage", "size": len(text),
            "detail": f"{gw}x{gh}, {colours}c", "psnr": q.psnr, "ssim": q.ssim,
        })

        for fmt, name in (("JPEG", "jpeg"), ("WEBP", "webp")):
            size, dec, quality = match_binary(img, fmt, budget)
            q = llmimg.compare(img, dec)
            rows.append({
                "budget": budget, "format": name, "size": size,
                "detail": f"q={quality}", "psnr": q.psnr, "ssim": q.ssim,
            })
    return rows


def format_table(rows: list[dict]) -> str:
    lines = [
        "| Budget | Format | Actual | Detail | PSNR dB | SSIM |",
        "|---:|---|---:|---|---:|---:|",
    ]
    for r in rows:
        psnr = "inf" if math.isinf(r["psnr"]) else f"{r['psnr']:.2f}"
        lines.append(
            f"| {r['budget']} | {r['format']} | {r['size']} | {r['detail']} | "
            f"{psnr} | {r['ssim']:.4f} |"
        )
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=".llmage vs JPEG/WebP quality benchmark")
    ap.add_argument("image", nargs="?", help="input image (default: synthetic demo)")
    ap.add_argument("--budgets", default="1000,2000,4000", help="comma-separated budgets")
    ap.add_argument("--max-side", type=int, default=96, help="max .llmage grid side")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    budgets = [int(x) for x in args.budgets.split(",") if x.strip()]
    img = Image.open(args.image).convert("RGB") if args.image else demo_image()
    rows = benchmark_image(img, budgets=budgets, max_side=args.max_side, seed=args.seed)
    print(json.dumps(rows, indent=2) if args.json else format_table(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
