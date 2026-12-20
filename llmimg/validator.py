"""llmimg.validator — structural validation and canonical normalization."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional

import numpy as np

from .format import (
    HEX_RE,
    MAX_GRID,
    REV_TOKEN_RE,
    SIZE_RE,
    TOKEN_RE,
    build_grid,
    load_text,
    parse_llmage,
    rgb_to_hex,
    strip_data_prefix,
)

__all__ = ["ValidationReport", "validate", "normalize"]

MAX_ERRORS = 100


@dataclass
class ValidationReport:
    """Result of :func:`validate`: facts, errors and warnings."""

    ok: bool = False
    width: Optional[int] = None
    height: Optional[int] = None
    colors: int = 0
    rows: int = 0
    runs: int = 0
    chars: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    def __bool__(self) -> bool:
        return self.ok

    def summary(self) -> str:
        if self.width is None:
            return f"INVALID ({len(self.errors)} errors)"
        status = "OK" if self.ok else "FAIL"
        return (
            f"{status}: {self.width}x{self.height}, {self.colors} colours, "
            f"{self.rows} rows, {self.runs} runs, {self.chars} chars"
        )


def validate(llmage_data) -> ValidationReport:
    """Check a .llmage payload and return a structured :class:`ValidationReport`."""
    text = load_text(llmage_data)
    report = ValidationReport(chars=len(text))
    errors = report.errors
    warnings = report.warnings
    truncated = False

    def err(msg: str) -> None:
        nonlocal truncated
        if len(errors) < MAX_ERRORS:
            errors.append(msg)
        else:
            truncated = True

    parts = [p.strip() for p in text.split("|")]
    w = h = None
    palette: dict = {}
    data = ""

    if len(parts) < 3:
        err("expected three '|'-separated sections: S|P|D")
    else:
        m = SIZE_RE.match(parts[0])
        if not m:
            err(f"invalid SIZE section: {parts[0][:40]!r}")
        else:
            w, h = int(m.group(1)), int(m.group(2))
            if not (1 <= w <= MAX_GRID and 1 <= h <= MAX_GRID):
                err(f"unsupported size {w}x{h} (allowed 1..{MAX_GRID})")
                w = h = None

        pal_part = parts[1]
        if pal_part[:2].lower() != "p:":
            warnings.append("palette section has no 'P:' prefix")
        else:
            pal_part = pal_part[2:]
        for item in pal_part.split(","):
            item = item.strip()
            if not item:
                continue
            letter, sep, color = item.partition("=")
            letter, color = letter.strip(), color.strip()
            if not sep or len(letter) != 1 or not letter.isalpha():
                err(f"bad palette entry: {item[:30]!r}")
                continue
            if not HEX_RE.match(color):
                err(f"invalid colour for {letter!r}: {color[:20]!r}")
                continue
            if letter in palette:
                err(f"duplicate palette letter {letter!r}")
            elif len(color) == 4:
                warnings.append(
                    f"3-digit hex for {letter!r}: {color} (canonical is #rrggbb)"
                )
            palette[letter] = color

        if not palette:
            err("palette is empty or malformed")

        data = strip_data_prefix("|".join(parts[2:]))

    report.width, report.height = w, h
    report.colors = len(palette)

    if w is not None and h is not None and len(parts) >= 3:
        rows = data.split("/") if data else []
        report.rows = len(rows)
        if not data:
            err("missing DATA section")
        elif len(rows) != h:
            err(f"expected {h} rows, got {len(rows)}")

        used: set = set()
        run_total = 0
        for y, row in enumerate(rows[:h]):
            total, row_runs = 0, 0
            pos, delim = 0, True
            saw_token, last_comma = False, False
            while pos < len(row):
                ch = row[pos]
                if ch.isspace():
                    delim = True
                    pos += 1
                    continue
                if ch == ",":
                    if not saw_token:
                        err(f"row {y + 1}: empty run before ','")
                    delim, saw_token, last_comma = True, False, True
                    pos += 1
                    continue
                m = TOKEN_RE.match(row, pos)
                if m:
                    if not delim:
                        err(f"row {y + 1}: missing comma before {m.group(0)!r}")
                    count, letter = int(m.group(1)), m.group(2)
                    if count == 0:
                        err(f"row {y + 1}: zero count in {m.group(0)!r}")
                    if letter not in palette:
                        err(f"row {y + 1}: undefined palette letter {letter!r}")
                    else:
                        used.add(letter)
                    total += count
                    row_runs += 1
                    pos, delim, saw_token, last_comma = m.end(), False, True, False
                    continue
                m = REV_TOKEN_RE.match(row, pos)
                if m:
                    if not delim:
                        err(f"row {y + 1}: missing comma before {m.group(0)!r}")
                    fixed = f"{m.group(2)}{m.group(1)}{m.group(3)}"
                    err(f"row {y + 1}: reversed run {m.group(0)!r} (expected {fixed!r})")
                    count, letter = int(m.group(2)), m.group(1)
                    if count == 0:
                        err(f"row {y + 1}: zero count in {m.group(0)!r}")
                    if letter not in palette:
                        err(f"row {y + 1}: undefined palette letter {letter!r}")
                    else:
                        used.add(letter)
                    total += count
                    row_runs += 1
                    pos, delim, saw_token, last_comma = m.end(), False, True, False
                    continue
                err(f"row {y + 1}: unexpected character {ch!r}")
                pos, delim, last_comma = pos + 1, True, False
            if last_comma:
                err(f"row {y + 1}: trailing comma")
            if row_runs == 0:
                err(f"row {y + 1}: no runs")
            elif total != w:
                err(f"row {y + 1}: width {total} != {w}")
            run_total += row_runs
        report.runs = run_total

        if palette and used:
            unused = [lt for lt in palette if lt not in used]
            if unused:
                warnings.append("unused palette letters: " + "".join(unused))

    if truncated:
        errors.append(f"… more than {MAX_ERRORS} errors, output truncated")
    report.ok = not report.errors
    return report


def normalize(llmage_data) -> str:
    """Re-emit a canonical single-line .llmage string.

    Repairs match :func:`llmimg.decode`: glued/reversed runs, wrong widths,
    missing rows and unknown letters. Unused palette entries are dropped and
    runs are comma-separated, merged and width-accurate.
    """
    w, h, palette, raw = parse_llmage(llmage_data)
    grid, star, tilde = build_grid(w, h, palette, raw)
    letters = list(palette)
    used_idx = sorted(int(i) for i in np.unique(grid))
    letter_of = {i: letters[i] for i in used_idx}

    rows = []
    for y in range(h):
        toks = []
        x = 0
        while x < w:
            idx = int(grid[y, x])
            s, t = bool(star[y, x]), bool(tilde[y, x])
            x0 = x
            while (
                x < w
                and int(grid[y, x]) == idx
                and bool(star[y, x]) == s
                and bool(tilde[y, x]) == t
            ):
                x += 1
            mod = ("*" if s else "") + ("~" if t else "")
            toks.append(f"{x - x0}{letter_of[idx]}{mod}")
        rows.append(",".join(toks))

    pal_str = ",".join(
        f"{letters[i]}={rgb_to_hex(palette[letters[i]])}" for i in used_idx
    )
    return f"S:{w}x{h}|P:{pal_str}|{'/'.join(rows)}"
