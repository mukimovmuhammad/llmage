"""Generate the 64x64 cat face artwork.

Usage:
    python examples/generators/make_cat.py

Writes examples/gallery/cat.llmage and examples/gallery/cat.png.
Call ``build(out_dir)`` to generate into another directory.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:  # prefer the checkout over an installed llmimg
    sys.path.insert(0, str(ROOT))

import llmimg

GALLERY = ROOT / "examples" / "gallery"
W = H = 64

PALETTE = {
    "a": "#cfe8f7",  # pastel blue background
    "b": "#f6a94a",  # ginger fur
    "c": "#d9822b",  # darker fur stripes
    "d": "#ffe6c7",  # cream muzzle
    "e": "#ff8a80",  # pink nose / inner ears
    "f": "#66bb6a",  # green eyes
    "g": "#3e2723",  # dark: pupils, mouth, whiskers
    "h": "#ffffff",  # eye highlight
}

HEAD = (31.5, 36.0, 21.0, 17.0)


def _make_grid() -> list[list[str]]:
    grid = [["a"] * W for _ in range(H)]

    def rect(x1: int, y1: int, x2: int, y2: int, c: str) -> None:
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                if 0 <= x < W and 0 <= y < H:
                    grid[y][x] = c

    def ellipse(cx: float, cy: float, rx: float, ry: float, c: str, clip=None) -> None:
        for y in range(H):
            for x in range(W):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    if clip is None or clip(x, y):
                        grid[y][x] = c

    def poly(points: list[tuple[float, float]], c: str) -> None:
        n = len(points)
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            for x in range(int(min(xs)), int(max(xs)) + 1):
                inside = False
                j = n - 1
                for i in range(n):
                    xi, yi = points[i]
                    xj, yj = points[j]
                    if ((yi > y) != (yj > y)) and (
                        x < (xj - xi) * (y - yi) / (yj - yi) + xi
                    ):
                        inside = not inside
                    j = i
                if inside and 0 <= x < W and 0 <= y < H:
                    grid[y][x] = c

    def line(x1: int, y1: int, x2: int, y2: int, c: str) -> None:
        steps = max(abs(x2 - x1), abs(y2 - y1)) * 2
        for i in range(steps + 1):
            t = i / steps
            x = int(round(x1 + (x2 - x1) * t))
            y = int(round(y1 + (y2 - y1) * t))
            if 0 <= x < W and 0 <= y < H:
                grid[y][x] = c

    def in_head(x: int, y: int) -> bool:
        cx, cy, rx, ry = HEAD
        return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1

    # --- ears (behind head) ---
    poly([(13, 8), (8, 29), (28, 20)], "b")
    poly([(50, 8), (55, 29), (35, 20)], "b")
    poly([(14, 13), (12, 24), (23, 20)], "e")
    poly([(49, 13), (51, 24), (40, 20)], "e")

    # --- head ---
    ellipse(*HEAD, "b")

    # --- tabby stripes on forehead (clipped to head) ---
    for cx, cy, rx, ry in [
        (26.5, 24, 1.6, 4.5),
        (31.5, 23, 1.6, 4.8),
        (36.5, 24, 1.6, 4.5),
    ]:
        ellipse(cx, cy, rx, ry, "c", clip=in_head)

    # --- cheek stripes ---
    for cx, cy in [(15.5, 33.5), (14.5, 37.5), (15.5, 41.5)]:
        ellipse(cx, cy, 3.2, 1.1, "c", clip=in_head)
        ellipse(63 - cx, cy, 3.2, 1.1, "c", clip=in_head)

    # --- cream muzzle ---
    ellipse(31.5, 45.5, 10.5, 6.5, "d")

    # --- eyes ---
    for ex in (22.5, 40.5):
        ellipse(ex, 35, 5.0, 6.5, "f")
        ellipse(ex, 35, 2.2, 4.6, "g")
        ellipse(ex - 1.3, 32.6, 1.6, 1.6, "h")

    # --- nose (pink rounded triangle) ---
    poly([(29, 42), (34, 42), (31.5, 46)], "e")
    ellipse(31.5, 42.6, 2.8, 1.4, "e")

    # --- mouth "w" ---
    rect(31, 47, 32, 48, "g")
    for x, y in [(30, 49), (29, 50), (28, 50), (27, 49), (27, 48)]:
        grid[y][x] = "g"
    for x, y in [(33, 49), (34, 50), (35, 50), (36, 49), (36, 48)]:
        grid[y][x] = "g"

    # --- whiskers ---
    for x1, y1, x2, y2 in [
        (19, 44, 4, 40),
        (18, 46, 3, 46),
        (19, 48, 4, 52),
        (44, 44, 59, 40),
        (45, 46, 60, 46),
        (44, 48, 59, 52),
    ]:
        line(x1, y1, x2, y2, "g")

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
    """Build the cat artwork; returns the .llmage string."""
    out = Path(out_dir) if out_dir is not None else GALLERY
    out.mkdir(parents=True, exist_ok=True)
    pal_s = ",".join(f"{k}={PALETTE[k]}" for k in sorted(PALETTE))
    llm = f"S:{W}x{H}|P:{pal_s}|{_rle(_make_grid())}"
    (out / "cat.llmage").write_text(llm, encoding="utf-8")
    llmimg.decode(llm, upscale=8, output_path=out / "cat.png", seed=7)
    return llm


if __name__ == "__main__":
    text = build()
    print(f"cat: {len(text)} chars -> {GALLERY / 'cat.llmage'} + cat.png")
