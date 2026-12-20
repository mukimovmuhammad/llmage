"""llmimg.grid — expand macros and resolve frame rows into pixel grids."""

from __future__ import annotations

from typing import Iterator, Tuple

import numpy as np

from .format import (
    MACRO_REF_RE,
    MAX_GRID,
    REV_HEAD_RE,
    RUN_HEAD_RE,
    LlmageDoc,
    parse_mods,
)

__all__ = ["expand_macros", "iter_runs", "build_frame", "build_frames"]


def expand_macros(row: str, macros: dict | None = None, depth: int = 8) -> str:
    """Replace ``@name`` / ``N@name`` references with macro run text.

    Unknown macros expand to nothing (tolerant); nesting is limited by depth.
    """
    if not macros or "@" not in row:
        return row
    if depth <= 0:
        return MACRO_REF_RE.sub("", row)

    def repl(m):
        count = int(m.group(1)) if m.group(1) else 1
        body = macros.get(m.group(2))
        if body is None or count <= 0:
            return ""
        count = min(count, MAX_GRID)
        inner = expand_macros(body, macros, depth - 1)
        return ",".join([inner] * count)

    return MACRO_REF_RE.sub(repl, row)


def iter_runs(row: str) -> Iterator[Tuple[int, str, str]]:
    """Yield ``(count, letter, modifiers)`` left to right.

    Normal runs ``<count><letter><mods>`` are matched first, so glued runs
    (``4a8c4a``) decode correctly; reversed tokens ``<letter><count>`` are
    accepted only as a fallback repair. Everything else is skipped as junk.
    """
    pos, n = 0, len(row)
    while pos < n:
        m = RUN_HEAD_RE.match(row, pos)
        if m:
            yield int(m.group(1)), m.group(2), m.group(3)
            pos = m.end()
            continue
        m = REV_HEAD_RE.match(row, pos)
        if m:
            yield int(m.group(2)), m.group(1), m.group(3)
            pos = m.end()
        else:
            pos += 1


def build_frame(w: int, h: int, palette: dict, frame_text: str,
                macros: dict | None = None):
    """Resolve one frame into ``(grid, star, tilde, mat)`` arrays.

    ``grid`` is ``(h, w)`` int64 palette indices; ``star``/``tilde`` are bool
    masks; ``mat`` is ``(h, w)`` ``U1`` with the material letter (``g``, ``f``,
    ``w``, ``b``, ``s``) or an empty string for generic/no texture.
    """
    letters = list(palette)
    letter_idx = {lt: i for i, lt in enumerate(letters)}
    # colour used for unknown letters: nearest palette RGB to mid-grey
    fallback = min(
        letters, key=lambda lt: sum((c - 128) ** 2 for c in palette[lt][:3])
    )
    fb_idx = letter_idx[fallback]

    grid = np.zeros((h, w), dtype=np.int64)
    star = np.zeros((h, w), dtype=bool)
    tilde = np.zeros((h, w), dtype=bool)
    mat = np.zeros((h, w), dtype="U1")

    rows = frame_text.split("/")
    prev_first = fb_idx
    for y in range(h):
        row = expand_macros(rows[y] if y < len(rows) else "", macros)
        line, line_star, line_tilde, line_mat = [], [], [], []
        for n, lt, mod in iter_runs(row):
            if len(line) >= w:
                break  # anything past the row width is trimmed anyway
            if n <= 0:
                n = 1
            n = min(n, w - len(line))
            idx = letter_idx.get(lt, fb_idx)
            s, material, t = parse_mods(mod)
            line.extend([idx] * n)
            line_star.extend([s] * n)
            line_tilde.extend([t] * n)
            line_mat.extend([material] * n)

        if len(line) < w:
            pad = w - len(line)
            if line:
                last_idx = line[-1]
                last_flags = (line_star[-1], line_tilde[-1], line_mat[-1])
            else:
                last_idx = prev_first
                last_flags = (False, False, "")
            line.extend([last_idx] * pad)
            line_star.extend([last_flags[0]] * pad)
            line_tilde.extend([last_flags[1]] * pad)
            line_mat.extend([last_flags[2]] * pad)

        grid[y] = np.asarray(line[:w], dtype=np.int64)
        star[y] = np.asarray(line_star[:w], dtype=bool)
        tilde[y] = np.asarray(line_tilde[:w], dtype=bool)
        mat[y] = np.asarray(line_mat[:w], dtype="U1")
        prev_first = int(grid[y, 0])

    return grid, star, tilde, mat


def build_frames(doc: LlmageDoc):
    """Build all frames of a parsed document."""
    frames = doc.frames or [""]
    return [
        build_frame(doc.width, doc.height, doc.palette, f, doc.macros)
        for f in frames
    ]
