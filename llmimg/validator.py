"""llmimg.validator — structural validation for .llmage (format 1.1)."""

from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from .format import (
    HEX_RE,
    MACRO_NAME_RE,
    MACRO_REF_RE,
    MAX_GRID,
    REV_HEAD_RE,
    RUN_HEAD_RE,
    SIZE_RE,
    hex_to_rgba,
    load_text,
    modifier_issue,
    parse_mods,
    strip_data_prefix,
)
from .normalizer import normalize
from .report import ValidationReport

__all__ = ["ValidationReport", "validate", "normalize"]

MAX_ERRORS = 100


def validate(llmage_data) -> ValidationReport:
    """Check a .llmage payload and return a structured :class:`ValidationReport`."""
    text = load_text(llmage_data)
    report = ValidationReport(chars=len(text))
    errors, warnings = report.errors, report.warnings
    truncated = False

    def err(msg: str) -> None:
        nonlocal truncated
        if len(errors) < MAX_ERRORS:
            errors.append(msg)
        else:
            truncated = True

    parts = [p.strip() for p in text.split("|")]
    w: Optional[int] = None
    h: Optional[int] = None
    palette: Dict[str, Tuple[int, int, int, int]] = {}
    macro_bodies: Dict[str, str] = {}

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
            elif len(color) == 9 and color[-2:].lower() == "ff":
                warnings.append(
                    f"opaque alpha in {letter!r}: {color} (canonical is #rrggbb)"
                )
            palette[letter] = hex_to_rgba(color)

        if not palette:
            err("palette is empty or malformed")

        data_parts: List[str] = []
        for part in parts[2:]:
            if part[:2].upper() == "R:":
                for entry in part[2:].split(";"):
                    entry = entry.strip()
                    if not entry:
                        err("empty macro entry in R: section")
                        continue
                    name, sep, body = entry.partition("=")
                    name, body = name.strip(), body.strip()
                    if not sep or not MACRO_NAME_RE.match(name):
                        err(f"bad macro definition: {entry[:40]!r}")
                        continue
                    if name in macro_bodies:
                        err(f"duplicate macro {name!r}")
                    if not body:
                        err(f"macro {name!r} has empty body")
                    macro_bodies[name] = body
            else:
                data_parts.append(part)

    def scan(segment: str, ctx: str, is_row: bool) -> dict:
        """Scan one row / macro body: runs, macro refs, letters and errors."""
        direct = runs = 0
        letters: Set[str] = set()
        mats: Set[str] = set()
        refs: List[Tuple[int, str]] = []
        pos, delim, saw, last_comma = 0, True, False, False
        while pos < len(segment):
            ch = segment[pos]
            if ch.isspace():
                delim = True
                pos += 1
                continue
            if ch == ",":
                if not saw:
                    err(f"{ctx}: empty run before ','")
                delim, saw, last_comma = True, False, True
                pos += 1
                continue
            m = MACRO_REF_RE.match(segment, pos)
            if m:
                if not delim:
                    err(f"{ctx}: missing comma before {m.group(0)!r}")
                count = int(m.group(1)) if m.group(1) else 1
                name = m.group(2)
                if count == 0:
                    err(f"{ctx}: zero count in {m.group(0)!r}")
                if name not in macro_bodies:
                    err(f"{ctx}: undefined macro '@{name}'")
                else:
                    refs.append((count, name))
                runs += 1
                pos, delim, saw, last_comma = m.end(), False, True, False
                continue
            m = RUN_HEAD_RE.match(segment, pos)
            if not m:
                m = REV_HEAD_RE.match(segment, pos)
            if m:
                if not delim:
                    err(f"{ctx}: missing comma before {m.group(0)!r}")
                reversed_run = m.group(0)[0].isalpha()
                if reversed_run:
                    letter, count, mods = m.group(1), int(m.group(2)), m.group(3)
                    fixed = f"{m.group(2)}{m.group(1)}{m.group(3)}"
                    err(f"{ctx}: reversed run {m.group(0)!r} (expected {fixed!r})")
                else:
                    count, letter, mods = int(m.group(1)), m.group(2), m.group(3)
                if count == 0:
                    err(f"{ctx}: zero count in {m.group(0)!r}")
                if letter not in palette:
                    err(f"{ctx}: undefined palette letter {letter!r}")
                else:
                    letters.add(letter)
                issue = modifier_issue(mods)
                if issue:
                    err(f"{ctx}: {issue} in {m.group(0)!r}")
                _, material, _ = parse_mods(mods)
                if material:
                    mats.add(material)
                direct += count
                runs += 1
                pos, delim, saw, last_comma = m.end(), False, True, False
                continue
            err(f"{ctx}: unexpected character {ch!r}")
            pos, delim, last_comma = pos + 1, True, False
        if last_comma:
            err(f"{ctx}: trailing comma")
        if is_row and runs == 0:
            err(f"{ctx}: no runs")
        return {"width": direct, "runs": runs, "letters": letters,
                "refs": refs, "mats": mats}

    macro_scan = {name: scan(body, f"macro {name!r}", False)
                  for name, body in macro_bodies.items()}
    resolved: Dict[str, Tuple[int, Set[str]]] = {}
    cycles: Set[str] = set()

    def resolve(name: str, stack: Tuple[str, ...] = ()) -> Tuple[int, Set[str]]:
        if name in resolved:
            return resolved[name]
        if name in stack:
            chain = " -> ".join(stack[stack.index(name):] + (name,))
            if chain not in cycles:
                cycles.add(chain)
                err(f"macro cycle: {chain}")
            return 0, set()
        body = macro_scan.get(name)
        if body is None:
            return 0, set()
        total, letters = body["width"], set(body["letters"])
        for count, ref in body["refs"]:
            if count and ref in macro_bodies:
                rw, rl = resolve(ref, stack + (name,))
                total += count * rw
                letters |= rl
        if not stack:
            resolved[name] = (total, letters)
        return total, letters

    for name in macro_bodies:
        resolve(name)

    report.width, report.height = w, h
    report.colors = len(palette)
    report.macros = len(macro_bodies)
    report.has_alpha = any(c[3] < 255 for c in palette.values())

    data = strip_data_prefix("|".join(data_parts)) if len(parts) >= 3 else ""
    frames = [f.strip() for f in data.split(";")] if data else []
    report.frames = len(frames)

    if w is not None and h is not None and len(parts) >= 3:
        used_letters: Set[str] = set()
        used_macros: Set[str] = set()
        row_mats: Set[str] = set()
        run_total = row_count = 0
        if not data:
            err("missing DATA section")
        multi = len(frames) > 1
        for fi, frame_text in enumerate(frames):
            prefix = f"frame {fi + 1} " if multi else ""
            rows = frame_text.split("/") if frame_text else []
            row_count += len(rows)
            if len(rows) != h:
                err(f"{prefix}expected {h} rows, got {len(rows)}")
            for y, row in enumerate(rows[:h]):
                ctx = f"{prefix}row {y + 1}"
                info = scan(row, ctx, True)
                run_total += info["runs"]
                used_letters |= info["letters"]
                row_mats |= info["mats"]
                total = info["width"]
                for count, ref in info["refs"]:
                    used_macros.add(ref)
                    rw, rl = resolved.get(ref, (0, set()))
                    if count:
                        total += count * rw
                        used_letters |= rl
                if info["runs"] and total != w:
                    err(f"{ctx}: width {total} != {w}")
        report.rows, report.runs = row_count, run_total

        reachable: Set[str] = set()
        pending = list(used_macros)
        while pending:
            name = pending.pop()
            if name in reachable or name not in macro_scan:
                continue
            reachable.add(name)
            row_mats |= macro_scan[name]["mats"]
            pending.extend(ref for _c, ref in macro_scan[name]["refs"])
        report.materials = sorted(row_mats)
        unused_macros = [name for name in macro_bodies if name not in reachable]
        if unused_macros:
            warnings.append("unused macros: " + ", ".join(unused_macros))
        if palette and used_letters:
            unused = [lt for lt in palette if lt not in used_letters]
            if unused:
                warnings.append("unused palette letters: " + "".join(unused))

    if truncated:
        errors.append(f"… more than {MAX_ERRORS} errors, output truncated")
    report.ok = not report.errors
    return report
