"""llmimg.normalizer — canonical re-emission of .llmage documents."""

from __future__ import annotations

from typing import List

import numpy as np

from .format import format_mods, parse_document, rgba_to_hex
from .grid import build_frames

__all__ = ["normalize"]


def _canonical_row(grid, star, tilde, mat, y: int, w: int, letter_of) -> str:
    toks: List[str] = []
    x = 0
    while x < w:
        idx = int(grid[y, x])
        s, t, m = bool(star[y, x]), bool(tilde[y, x]), str(mat[y, x])
        x0 = x
        while (
            x < w
            and int(grid[y, x]) == idx
            and bool(star[y, x]) == s
            and bool(tilde[y, x]) == t
            and str(mat[y, x]) == m
        ):
            x += 1
        toks.append(f"{x - x0}{letter_of[idx]}{format_mods(s, m, t)}")
    return ",".join(toks)


def normalize(llmage_data) -> str:
    """Re-emit a canonical single-line .llmage string.

    Repairs match :func:`llmimg.decode`: glued/reversed runs, wrong widths,
    missing rows and unknown letters. Macros are expanded, unused palette
    entries dropped, runs comma-separated, merged and width-accurate.
    Palette colours use canonical ``#rrggbb`` or ``#rrggbbaa``.
    """
    doc = parse_document(llmage_data)
    frames = build_frames(doc)
    letters = list(doc.palette)

    used = set()
    for grid, _star, _tilde, _mat in frames:
        used.update(int(i) for i in np.unique(grid))
    used_idx = sorted(used)
    letter_of = {i: letters[i] for i in used_idx}

    frame_texts = []
    for grid, star, tilde, mat in frames:
        rows = [
            _canonical_row(grid, star, tilde, mat, y, doc.width, letter_of)
            for y in range(doc.height)
        ]
        frame_texts.append("/".join(rows))

    pal_str = ",".join(
        f"{letters[i]}={rgba_to_hex(doc.palette[letters[i]])}" for i in used_idx
    )
    return (
        f"S:{doc.width}x{doc.height}|P:{pal_str}|"
        f"{';'.join(frame_texts)}"
    )
