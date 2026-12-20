"""llmimg.format — parsing primitives for .llmage text (format 1.1).

Format 1.1 is backward compatible with 1.0:

- palette entries may be ``#rgb``, ``#rrggbb`` or ``#rrggbbaa`` (alpha);
- run modifiers may combine texture materials (``*g`` grass, ``*f`` foliage,
  ``*w`` water, ``*b`` brick, ``*s`` sky), generic ``*`` and smooth ``~``;
- frames are separated by ``;`` in the data section;
- an optional macro section ``R:name=runs;...`` defines ``@name`` / ``N@name``
  references usable in rows.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple, Union

__all__ = [
    "LlmageParseError",
    "MAX_GRID",
    "MATERIALS",
    "MATERIAL_NAMES",
    "SIZE_RE",
    "HEX_RE",
    "RUN_HEAD_RE",
    "REV_HEAD_RE",
    "MACRO_REF_RE",
    "MACRO_NAME_RE",
    "hex_to_rgba",
    "rgba_to_hex",
    "load_text",
    "strip_data_prefix",
    "parse_mods",
    "modifier_issue",
    "format_mods",
    "LlmageDoc",
    "split_sections",
    "parse_palette",
    "parse_macros",
    "parse_document",
]

MAX_GRID = 4096  # guard against absurd hallucinated sizes
MATERIALS = "gfwbs"
MATERIAL_NAMES = {
    "g": "grass", "f": "foliage", "w": "water", "b": "brick", "s": "sky",
}

SIZE_RE = re.compile(r"^S:\s*(\d+)\s*x\s*(\d+)\s*$")
HEX_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_MOD = r"(?:\*(?:[gfwbs])?|~)*"
RUN_HEAD_RE = re.compile(r"(\d+)([a-zA-Z])(" + _MOD + r")")
REV_HEAD_RE = re.compile(r"([a-zA-Z])(\d+)(" + _MOD + r")")
MACRO_REF_RE = re.compile(r"(\d*)@([A-Za-z_][A-Za-z0-9_]*)")
MACRO_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class LlmageParseError(ValueError):
    """Raised when the .llmage payload cannot be parsed."""


@dataclass
class LlmageDoc:
    """Parsed (tolerant) .llmage document."""

    width: int
    height: int
    palette: Dict[str, Tuple[int, int, int, int]]
    frames: List[str] = field(default_factory=list)
    macros: Dict[str, str] = field(default_factory=dict)


def hex_to_rgba(value: str) -> Tuple[int, int, int, int]:
    s = value.lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s) + "ff"
    elif len(s) == 6:
        s += "ff"
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4, 6))


def rgba_to_hex(rgba) -> str:
    r, g, b = (int(rgba[i]) for i in range(3))
    a = int(rgba[3]) if len(rgba) > 3 else 255
    if a >= 255:
        return f"#{r:02x}{g:02x}{b:02x}"
    return f"#{r:02x}{g:02x}{b:02x}{a:02x}"


def load_text(text: Union[str, bytes, Path]) -> str:
    """Return raw .llmage text from a string, raw bytes or a file path."""
    if isinstance(text, bytes):
        text = text.decode("utf-8", errors="replace")
    text = str(text).strip().lstrip("\ufeff")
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


def parse_mods(mod: str) -> Tuple[bool, str, bool]:
    """Parse a modifier string into ``(textured, material, smooth)``."""
    star = tilde = False
    material = ""
    i = 0
    while i < len(mod):
        ch = mod[i]
        if ch == "~":
            tilde = True
            i += 1
        elif ch == "*":
            star = True
            if i + 1 < len(mod) and mod[i + 1] in MATERIALS:
                material = mod[i + 1]
                i += 2
            else:
                i += 1
        else:
            i += 1
    return star, material, tilde


def modifier_issue(mod: str) -> str | None:
    """Return a description of an invalid modifier string, or ``None``."""
    stars: List[str] = []
    tildes = 0
    i = 0
    while i < len(mod):
        ch = mod[i]
        if ch == "~":
            tildes += 1
            i += 1
        elif ch == "*":
            if i + 1 < len(mod) and mod[i + 1] in MATERIALS:
                stars.append(mod[i + 1])
                i += 2
            else:
                stars.append("")
                i += 1
        else:
            return f"unexpected modifier character {ch!r}"
    materials = [s for s in stars if s]
    if len(stars) > 1:
        if materials and len(materials) != len(stars):
            return "invalid modifier combination (generic '*' mixed with a material)"
        if len(set(materials)) > 1:
            names = ", ".join(f"'*{m}'" for m in materials)
            return f"invalid modifier combination (conflicting materials {names})"
        return "invalid modifier combination (repeated '*' texture)"
    if tildes > 1:
        return "repeated '~' modifier"
    return None


def format_mods(star: bool, material: str, tilde: bool) -> str:
    """Canonical modifier string: material/``*`` first, then ``~``."""
    if material:
        out = "*" + material
    elif star:
        out = "*"
    else:
        out = ""
    if tilde:
        out += "~"
    return out


def split_sections(text: str) -> Tuple[str, str, List[str]]:
    """Split into ``(size_part, palette_part, rest_parts)``; needs 3+ parts."""
    parts = [p.strip() for p in text.split("|")]
    if len(parts) < 3:
        raise LlmageParseError("expected three '|'-separated sections: S|P|D")
    return parts[0], parts[1], parts[2:]


def parse_palette(pal_part: str) -> Dict[str, Tuple[int, int, int, int]]:
    """Tolerant palette parser: valid ``letter=#hex`` entries, junk skipped."""
    palette: Dict[str, Tuple[int, int, int, int]] = {}
    s = pal_part.strip()
    if s[:2].lower() == "p:":
        s = s[2:]
    for item in s.split(","):
        item = item.strip()
        if "=" not in item:
            continue
        letter, _, color = item.partition("=")
        letter, color = letter.strip(), color.strip()
        if len(letter) != 1 or not letter.isalpha():
            continue
        if not HEX_RE.match(color):
            continue
        palette[letter] = hex_to_rgba(color)
    return palette


def parse_macros(content: str) -> Dict[str, str]:
    """Tolerant macro section parser (content after ``R:``)."""
    macros: Dict[str, str] = {}
    for entry in content.split(";"):
        entry = entry.strip()
        if not entry:
            continue
        name, sep, body = entry.partition("=")
        name, body = name.strip(), body.strip()
        if sep and MACRO_NAME_RE.match(name):
            macros[name] = body
    return macros


def parse_document(text: Union[str, bytes, Path]) -> LlmageDoc:
    """Parse a .llmage string (tolerantly) into a :class:`LlmageDoc`."""
    raw = load_text(text)
    size_part, pal_part, rest = split_sections(raw)

    m = SIZE_RE.match(size_part)
    if not m:
        raise LlmageParseError(f"invalid SIZE section: {size_part!r}")
    w, h = int(m.group(1)), int(m.group(2))
    if not (1 <= w <= MAX_GRID and 1 <= h <= MAX_GRID):
        raise LlmageParseError(f"unsupported size {w}x{h}")

    palette = parse_palette(pal_part)
    if not palette:
        raise LlmageParseError("palette is empty or malformed")

    macros: Dict[str, str] = {}
    data_parts: List[str] = []
    for part in rest:
        if part[:2].upper() == "R:":
            macros.update(parse_macros(part[2:]))
        else:
            data_parts.append(part)

    data = strip_data_prefix("|".join(data_parts))
    frames = [f.strip() for f in data.split(";")] if data else [""]
    return LlmageDoc(width=w, height=h, palette=palette, frames=frames, macros=macros)
