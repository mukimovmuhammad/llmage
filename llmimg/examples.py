"""llmimg.examples — built-in example documents for the playground and docs."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from .prompts import LANDSCAPE_EXAMPLE, TREE_EXAMPLE

__all__ = [
    "MATERIALS_EXAMPLE",
    "MACROS_EXAMPLE",
    "ALPHA_EXAMPLE",
    "ANIMATION_EXAMPLE",
    "BUILTIN_EXAMPLES",
    "get_examples",
]

MATERIALS_EXAMPLE = (
    "S:24x14|P:a=#87ceeb,b=#1e88e5,c=#b5533c,d=#4caf50|"
    "24a*s/24a*s/24a*s/24a*s/24a*s/24b*w/24b*w/24b*w/"
    "24c*b/24c*b/24c*b/24d*g/24d*g/24d*g"
)

MACROS_EXAMPLE = (
    "S:16x6|P:a=#f4d03f,b=#2c3e50,c=#e74c3c|"
    "@wall/@wall/@wall/@wall/@wall/@roof|"
    "R:wall=2b,12a,2b;roof=4c,8c,4c"
)

ALPHA_EXAMPLE = (
    "S:8x8|P:a=#00000000,b=#4caf50,c=#ffffff80,d=#ff6b6bcc|"
    "2a,4c,2a/8a/8a/1a,6b,1a/1a,2d,2b,2d,1a/1a,6b,1a/8a/2a,4c,2a"
)

ANIMATION_EXAMPLE = (
    "S:8x6|P:a=#87ceeb,b=#ffcc00,c=#4caf50|"
    "8a/8a/8a/2a,4b,2a/8a/8c;"
    "8a/8a/2a,4b,2a/8a/8a/8c;"
    "8a/2a,4b,2a/8a/8a/8a/8c"
)

BUILTIN_EXAMPLES = [
    {"id": "tree", "name": "Tree (prompt example)", "text": TREE_EXAMPLE,
     "note": "16x16 classic example from get_prompt()"},
    {"id": "landscape", "name": "Landscape (prompt example)",
     "text": LANDSCAPE_EXAMPLE, "note": "24x12 classic example with ~ gradients"},
    {"id": "materials", "name": "Materials 1.1 (*s *w *b *g)", "text": MATERIALS_EXAMPLE,
     "note": "sky, water, brick and grass material textures"},
    {"id": "macros", "name": "Macros 1.1 (R: / @name)", "text": MACROS_EXAMPLE,
     "note": "repeated wall pattern defined once and reused"},
    {"id": "alpha", "name": "Transparency 1.1 (#rrggbbaa)", "text": ALPHA_EXAMPLE,
     "note": "RGBA output with transparent border and translucent centre"},
    {"id": "animation", "name": "Animation 1.1 (; frames)", "text": ANIMATION_EXAMPLE,
     "note": "three frames; use Decode or Play animation (GIF)"},
]


def get_examples(include_gallery: bool = True) -> List[Dict[str, str]]:
    """Return playground examples, optionally including ``examples/gallery``."""
    items = [dict(entry) for entry in BUILTIN_EXAMPLES]
    if include_gallery:
        gallery = Path(__file__).resolve().parent.parent / "examples" / "gallery"
        for path in sorted(gallery.glob("*.llmage")):
            try:
                text = path.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if not text:
                continue
            items.append({
                "id": "gallery-" + path.stem,
                "name": "Gallery: " + path.stem,
                "text": text,
                "note": "examples/gallery/" + path.name,
            })
    return items
