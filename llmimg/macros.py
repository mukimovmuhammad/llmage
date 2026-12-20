"""llmimg.macros — optional automatic macro extraction for .llmage text."""

from __future__ import annotations

from collections import Counter
from typing import List, Optional, Tuple

__all__ = ["apply_macros"]

_MAX_SEQ = 4
_MAX_MACROS = 8


def _find_candidate(rows: List[List[str]], defs: List[Tuple[str, str]]):
    counts: Counter = Counter()
    for row in rows:
        n = len(row)
        for i in range(n):
            if "@" in row[i]:
                continue
            for length in range(2, _MAX_SEQ + 1):
                if i + length > n:
                    break
                seq = row[i : i + length]
                if any("@" in tok for tok in seq):
                    break
                counts[tuple(seq)] += 1
    best = None
    best_key = None
    name = f"m{len(defs) + 1}"
    for seq, occ in counts.items():
        if occ < 2:
            continue
        body = ",".join(seq)
        def_cost = len(name) + 1 + len(body) + 1
        if not defs:
            def_cost += 3  # "|R:"
        orig_len = sum(len(tok) for tok in seq) + len(seq) - 1
        ref_len = 1 + len(name)  # @m1
        saving = occ * (orig_len - ref_len) - def_cost
        if saving <= 0:
            continue
        key = (saving, len(seq), seq)
        if best_key is None or key > best_key:
            best_key, best = key, (seq, name)
    return best


def _replace(rows: List[List[str]], seq: tuple, name: str) -> bool:
    length = len(seq)
    changed = False
    for ri, row in enumerate(rows):
        out: List[str] = []
        i, n = 0, len(row)
        while i < n:
            if i + length <= n and tuple(row[i : i + length]) == seq:
                count = 0
                while i + length <= n and tuple(row[i : i + length]) == seq:
                    count += 1
                    i += length
                out.append(f"@{name}" if count == 1 else f"{count}@{name}")
                changed = True
            else:
                out.append(row[i])
                i += 1
        rows[ri] = out
    return changed


def apply_macros(text: str) -> str:
    """Rewrite canonical 3-section .llmage text with an ``R:`` macro section.

    Finds repeated run sequences, defines ``m1``, ``m2``, … and emits
    ``@name`` / ``N@name`` references. Returns the input unchanged when no
    savings are possible (or when the text already has extra sections).
    """
    parts = text.split("|")
    if len(parts) != 3:
        return text
    head, pal, data = parts
    frames_rows = [
        [row.split(",") if row else [] for row in frame_text.split("/")]
        for frame_text in data.split(";")
    ]
    rows_all = [row for frame in frames_rows for row in frame]
    defs: List[Tuple[str, str]] = []
    for _ in range(_MAX_MACROS):
        candidate: Optional[tuple] = _find_candidate(rows_all, defs)
        if candidate is None:
            break
        seq, name = candidate
        if not _replace(rows_all, seq, name):
            break
        defs.append((name, ",".join(seq)))
    if not defs:
        return text

    idx = 0
    new_frames = []
    for frame in frames_rows:
        chunk = rows_all[idx : idx + len(frame)]
        idx += len(frame)
        new_frames.append("/".join(",".join(row) for row in chunk))
    r_section = "R:" + ";".join(f"{name}={body}" for name, body in defs)
    out = f"{head}|{pal}|{';'.join(new_frames)}|{r_section}"
    return out if len(out) < len(text) else text
