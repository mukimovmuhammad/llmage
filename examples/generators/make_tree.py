"""Generate the 64x64 tree artwork.

Usage:
    python examples/generators/make_tree.py

Writes examples/gallery/tree.llmage and examples/gallery/tree.png.
Call ``build(out_dir)`` to generate into another directory.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # prefer the checkout over an installed llmimg
    sys.path.insert(0, str(ROOT))

import llmimg

GALLERY = ROOT / "examples" / "gallery"
W = H = 64

PALETTE = {
    "a": "#8ecae6",  # sky
    "b": "#ffffff",  # clouds
    "c": "#2f5d2e",  # canopy dark
    "d": "#7cb342",  # canopy light
    "e": "#4e342e",  # trunk
    "f": "#4caf50",  # grass
    "g": "#ffd166",  # sun
}


def _make_grid() -> list[list[str]]:
    random.seed(2026)
    grid = [["a"] * W for _ in range(H)]

    # ground
    for y in range(58, H):
        for x in range(W):
            grid[y][x] = "f"

    # sun (top-right)
    for y in range(4, 13):
        for x in range(53, 62):
            if (x - 57.5) ** 2 + (y - 8.5) ** 2 <= 16:
                grid[y][x] = "g"

    # clouds
    def cloud(cx: float, cy: float, rx: float, ry: float) -> None:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if (
                    0 <= x < W
                    and 0 <= y < H
                    and ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1
                ):
                    grid[y][x] = "b"

    cloud(12, 10, 7, 3)
    cloud(34, 7, 6, 2.5)
    cloud(52, 14, 8, 3)

    # canopy: ellipse with highlights and speckle
    def canopy(x: int, y: int) -> str | None:
        dx = x - 32
        dy = y - 24
        rx, ry = 27.0, 20.0
        v = (dx / rx) ** 2 + (dy / ry) ** 2
        if v > 1.0:
            return None
        c = "c"
        if dx < -4 and dy < 4:
            c = "d"
        elif dy < -10:
            c = "d"
        if v > 0.75:
            edge_p = (v - 0.75) / 0.25
            if random.random() < edge_p * 0.6:
                c = "d"
        if random.random() < 0.05:
            c = "d"
        return c

    for y in range(H):
        for x in range(W):
            c = canopy(x, y)
            if c:
                grid[y][x] = c

    # trunk: tapered, widening toward the base
    for y in range(44, 58):
        t = (y - 44) / 14.0
        half = 2 + int(t * 1.8)
        for x in range(32 - half, 33 + half):
            if 0 <= x < W:
                grid[y][x] = "e"

    return grid


def _rle(grid: list[list[str]]) -> str:
    rows = []
    for y in range(H):
        row = grid[y]
        parts = []
        i = 0
        while i < W:
            j = i
            while j < W and row[j] == row[i]:
                j += 1
            parts.append(f"{j - i}{row[i]}")
            i = j
        rows.append(",".join(parts))
    return "/".join(rows)


def build(out_dir: str | Path | None = None) -> str:
    """Build the tree artwork; returns the .llmage string."""
    out = Path(out_dir) if out_dir is not None else GALLERY
    out.mkdir(parents=True, exist_ok=True)
    pal_s = ",".join(f"{k}={PALETTE[k]}" for k in sorted(PALETTE))
    llm = f"S:{W}x{H}|P:{pal_s}|{_rle(_make_grid())}"
    (out / "tree.llmage").write_text(llm, encoding="utf-8")
    llmimg.decode(llm, upscale=8, output_path=out / "tree.png", seed=7)
    return llm


if __name__ == "__main__":
    text = build()
    print(f"tree: {len(text)} chars -> {GALLERY / 'tree.llmage'} + tree.png")
