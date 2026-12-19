"""Full round-trip demo: make a picture → encode → decode → save.

Run from the repository root:

    python examples/demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import llmimg  # noqa: E402


def make_landscape(size=(96, 64), seed=7) -> Image.Image:
    """A synthetic scene with a gradient sky, sun, hills and a path —
    deliberately rich in both smooth gradients (~) and texture (*)."""
    w, h = size
    rng = np.random.default_rng(seed)
    arr = np.zeros((h, w, 3), dtype=np.uint8)

    # gradient sky
    for y in range(h):
        t = y / max(1, h - 1)
        arr[y, :] = (
            int(120 + 90 * t),
            int(170 + 60 * t),
            int(230 - 30 * t),
        )

    # sun
    cx, cy, rad = int(w * 0.75), int(h * 0.25), int(h * 0.12)
    yy, xx = np.mgrid[0:h, 0:w]
    disc = (xx - cx) ** 2 + (yy - cy) ** 2 <= rad ** 2
    arr[disc] = (250, 220, 90)

    # distant hills
    prev = h // 2
    for x in range(w):
        prev = int(prev + rng.integers(-2, 3))
        prev = max(h // 3, min(h // 2 + 6, prev))
        arr[prev:, x] = (80, 110, 90)

    # near hills
    base = int(h * 0.72)
    arr2 = arr.copy()
    prev = base
    for x in range(w):
        prev = int(prev + rng.integers(-3, 4))
        prev = max(base - 24, min(h - 4, prev))
        arr2[prev:, x] = (46, 78, 52)

    # ground + path
    gy = int(h * 0.88)
    arr2[gy:] = (122, 82, 48)
    pw = max(4, w // 8)
    arr2[gy:, w // 2 - pw // 2: w // 2 + pw // 2] = (210, 180, 140)

    return Image.fromarray(arr2)


def main() -> None:
    out_dir = ROOT / "examples" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    src = out_dir / "input.png"
    llmage = out_dir / "input.llmage"
    result = out_dir / "result.png"

    make_landscape().save(src)

    # photo → text
    text = llmimg.encode(src, size=(64, 64), colors=16, save_to=llmage)
    print(f"Encoded -> {llmage} ({len(text)} chars)")
    print(f"  first 300 chars: {text[:300]} ...")

    # text → photo
    img = llmimg.decode(text, upscale=8, output_path=result)
    print(f"Decoded -> {img.size} -> {result}")

    # --- fault-tolerance demo: corrupt the text like a sloppy LLM would ---
    corrupted = (
        text.replace("|", " | ")               # stray spaces
        .replace("16a", "17a", 1)              # one row now 65 px wide
        .replace("S:64x64", "S:64x64")         # (size kept valid)
    )
    fixed = llmimg.decode(corrupted, upscale=2, output_path=out_dir / "result_fixed.png")
    print(f"Tolerant parse OK -> {fixed.size} -> {out_dir / 'result_fixed.png'}")


if __name__ == "__main__":
    main()
