"""llmimg.format — shared parser and canonical primitives for .llmage text."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, Tuple, Union

import numpy as np

__all__ = [
    "LlmageParseError",
    "MAX_GRID",
    "SIZE_RE",
    "HEX_RE",
    "TOKEN_RE",
    "REV_TOKEN_RE",
    "hex_to_rgb",
    "rgb_to_hex",
    "load_text",
    "strip_data_prefix",
    "parse_llmage",
    "iter_runs",
    "build_grid",
]

MAX_GRID = 4096  # guard against absurd hallucinated sizes
SIZE_RE = re.compile(r"^S:\s*(\d+)\s*x\s*(\d+)\s*$")
HEX_RE = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
TOKEN_RE = re.compile(r"(\d+)([a-zA-Z])([*~]?)")
REV_TOKEN_RE = re.compile(r"([a-zA-Z])(\d+)([*~]?)")


class LlmageParseError(ValueError):
    """Raised when the .llmage payload cannot be parsed."""


def hex_to_rgb(value: str) -> Tuple[int, int, int]:
    s = value.lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


def load_text(text: Union[str, bytes, Path]) -> str:
    """Return raw .llmage text from a string, raw bytes or a file path."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    text = str(text).strip().lstrip("\ufeff")

    # allow passing a path to a .llmage file
    try:
        if Path(text).is_file():
            text = Path(text).read_text(encoding="utf-8")
    except (OSError, ValueError):
        pass
    return text


def strip_data_prefix(data: str) -> str:
    """Drop the optional ``D:`` marker in front of the row data."""
    s = data.strip()
    if s[:2].lower() == "d:":
        s = s[2:].strip()
    return s


def parse_llmage(text: Union[str, bytes, Path]) -> Tuple[int, int, dict, str]:
    """Parse the S/P/D sections tolerantly and return ``(w, h, palette, data)``."""
    text = load_text(text)
    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        raise LlmageParseError("expected three '|'-separated sections: S|P|D")

    m = SIZE_RE.match(parts[0])
    if not m:
        raise LlmageParseError(f"invalid SIZE section: {parts[0]!r}")
    w, h = int(m.group(1)), int(m.group(2))
    if not (1 <= w <= MAX_GRID and 1 <= h <= MAX_GRID):
        raise LlmageParseError(f"unsupported size {w}x{h}")

    palette: dict = {}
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
        palette[letter] = hex_to_rgb(color)

    if not palette:
        raise LlmageParseError("palette is empty or malformed")

    return w, h, palette, "|".join(parts[2:])


def iter_runs(row: str) -> Iterator[Tuple[int, str, str]]:
    """Yield ``(count, letter, modifier)`` triples from left to right.

    Normal runs ``<count><letter>[modifier]`` are matched first, so glued runs
    (``4a8c4a``) decode correctly. Only when no normal run starts here is a
    reversed token ``<letter><count>`` accepted as a repair. Junk is skipped.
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


def build_grid(w: int, h: int, palette: dict, data: str):
    """Resolve frames' rows into ``(grid, star, tilde)`` arrays tolerantly."""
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

    rows = strip_data_prefix(data).split("/")
    prev = [fb_idx] * w
    for y in range(h):
        row = rows[y] if y < len(rows) else ""
        line, line_star, line_tilde = [], [], []
        for n, lt, mod in iter_runs(row):
            if len(line) >= w:
                break  # everything past the row width is trimmed anyway
            if n <= 0:
                n = 1
            n = min(n, w - len(line))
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
