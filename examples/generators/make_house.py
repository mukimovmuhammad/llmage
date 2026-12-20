"""Generate the 64x64 house artwork.

Usage:
    python examples/generators/make_house.py

Writes examples/gallery/house.llmage and examples/gallery/house.png.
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
    "a": "#8ecae6",  # sky
    "b": "#ffffff",  # clouds / window frames / smoke
    "c": "#4caf50",  # grass (textured with *)
    "d": "#f5e6c8",  # wall
    "e": "#b03a2e",  # roof
    "f": "#6d4c41",  # door
    "g": "#bfe8f9",  # window glass
    "h": "#ffd166",  # sun / door knob
    "i": "#8d6e63",  # chimney
    "j": "#cfcfcf",  # path
    "k": "#e3d3ae",  # wall shadow under eaves
}


def _make_grid() -> list[list[str]]:
    grid = [["a"] * W for _ in range(H)]

    def rect(x1: int, y1: int, x2: int, y2: int, c: str) -> None:
        for y in range(y1, y2 + 1):
            for x in range(x1, x2 + 1):
                if 0 <= x < W and 0 <= y < H:
                    grid[y][x] = c

    def ellipse(cx: float, cy: float, rx: float, ry: float, c: str) -> None:
        for y in range(H):
            for x in range(W):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                    grid[y][x] = c

    # sky is already filled; sun + clouds
    ellipse(54, 8, 4.5, 4.5, "h")
    ellipse(14, 9, 7, 2.5, "b")
    ellipse(17, 7, 4, 2, "b")
    ellipse(41, 6, 6, 2.2, "b")

    # grass
    rect(0, 57, W - 1, H - 1, "c")

    # chimney + smoke (behind roof)
    rect(40, 18, 43, 30, "i")
    ellipse(42, 15, 2, 1.5, "b")
    ellipse(45, 12, 2.5, 1.8, "b")
    ellipse(48, 9, 2, 1.4, "b")

    # roof triangle
    for y in range(18, 34):
        half = (y - 18) * (22 / 16)
        rect(int(round(31.5 - half)), y, int(round(31.5 + half)), y, "e")

    # house body + eave shadow
    rect(14, 34, 49, 56, "d")
    rect(14, 34, 49, 34, "k")

    # path from door
    for y in range(57, 64):
        t = (y - 57) / 6
        rect(int(round(28 - 3 * t)), y, int(round(35 + 3 * t)), y, "j")

    # door + knob
    rect(29, 46, 34, 56, "f")
    grid[52][33] = "h"

    # windows with white frames and cross bars
    def window(x1: int, y1: int, x2: int, y2: int) -> None:
        rect(x1, y1, x2, y2, "b")
        rect(x1 + 1, y1 + 1, x2 - 1, y2 - 1, "g")
        mx, my = (x1 + x2) // 2, (y1 + y2) // 2
        rect(x1 + 1, my, x2 - 1, my, "b")
        rect(mx, y1 + 1, mx, y2 - 1, "b")

    window(17, 39, 23, 45)
    window(40, 39, 46, 45)
    return grid


def _rle(grid: list[list[str]]) -> str:
    """RLE rows; commas separate runs; grass runs get the * texture modifier."""
    rows = []
    for y in range(H):
        row = grid[y]
        parts = []
        i = 0
        while i < W:
            j = i
            while j < W and row[j] == row[i]:
                j += 1
            run = f"{j - i}{row[i]}"
            if row[i] == "c":
                run += "*"
            parts.append(run)
            i = j
        rows.append(",".join(parts))
    return "/".join(rows)


def build(out_dir: str | Path | None = None) -> str:
    """Build the house artwork; returns the .llmage string."""
    out = Path(out_dir) if out_dir is not None else GALLERY
    out.mkdir(parents=True, exist_ok=True)
    pal_s = ",".join(f"{k}={PALETTE[k]}" for k in sorted(PALETTE))
    llm = f"S:{W}x{H}|P:{pal_s}|{_rle(_make_grid())}"
    (out / "house.llmage").write_text(llm, encoding="utf-8")
    llmimg.decode(llm, upscale=8, output_path=out / "house.png", seed=7)
    return llm


if __name__ == "__main__":
    text = build()
    print(f"house: {len(text)} chars -> {GALLERY / 'house.llmage'} + house.png")
