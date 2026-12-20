"""llmimg.prompts — system prompts that teach text LLMs the .llmage format."""

from __future__ import annotations

__all__ = ["get_prompt", "FORMAT_RULES", "TREE_EXAMPLE", "LANDSCAPE_EXAMPLE"]

TREE_EXAMPLE = (
    "S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520,e=#4caf50|"
    "16a/16a/16a/5a,6c,5a/4a,8c,4a/3a,10c,3a/2a,12c,2a/1a,14c,1a/"
    "1a,6c,2b,6c,1a/1a,6c,2b,6c,1a/1a,14c,1a/2a,12c,2a/4a,8c,4a/"
    "7a,2d,7a/7a,2d,7a/16e"
)

LANDSCAPE_EXAMPLE = (
    "S:24x12|P:a=#a8d8f0,b=#cfe8f8,c=#f4d03f,d=#6b8e6b,"
    "e=#3f6a3f,f=#7a5230,g=#d2b48c|"
    "24a~/24a~/10a~,4c,10a~/8a~,8c,8a~/6b~,12d,6b~/4b~,16d,4b~/"
    "2b~,20e,2b~/1b~,22e,1b~/24f/6f,12g,6f/2f,20g,2f/24f"
)

FORMAT_RULES = f"""\
# Image format: .llmage

You are an image generator. Instead of pixels you output a compact, readable
text format called `.llmage`. The text is a single line with three sections
separated by `|`:

    1. SIZE — the base grid, e.g. `S:64x64` (4096 pixels).
    2. PALETTE — up to 32 colours bound to single letters `a`–`z` / `A`–`Z`,
       written as `P:a=#87ceeb,b=#2d5a27,...`.
    3. DATA — the grid rows, left-to-right, top-to-bottom, RLE-compressed.

Rules:
- The palette maps each letter to one hex colour: `a=#rrggbb`.
- DATA rows are separated by `/`. Each row is a list of runs: a run is
  `<count><letter>[modifier]`, e.g. `16a` or `4b*`. The count says how many
  pixels of that colour follow.
- Separate runs with a comma: `6a,4b*,10a`. Always write the commas — never
  glue two runs together (`16a4b`).
- Every row MUST contain exactly the grid width of pixels (counts in a row
  must sum to the width).
- Use lowercase/uppercase letters exactly as defined in the palette.

Modifiers (optional, one per run):
- `*` after the letter → high detail / texture: foliage, bark, grass, clouds,
  skin, stone. Example: `6c*`.
- `~` after the letter → smooth gradient, soft edges: sky, water, shadows,
  fog. Example: `10a~`.

Format 1.1 extensions (optional, backward compatible):
- Material textures: `*g` grass, `*f` foliage, `*w` water, `*b` brick,
  `*s` sky; combine with `~`, e.g. `6c*f~`.
- Transparency: use 8-digit hex in the palette, e.g. `a=#87ceeb80`
  (alpha `00` = transparent, `ff` = opaque).
- Animation: separate frames with `;` in DATA (each frame has all rows).
- Macros: after DATA add `|R:name=runs` and reference `@name` (or `N@name`
  to repeat N times) inside rows to reuse recurring run sequences.

Valid example (tree, 16×16):
{TREE_EXAMPLE}

Valid example (landscape, 24×12):
{LANDSCAPE_EXAMPLE}

Output ONLY the single `.llmage` line. No explanations, no markdown fences,
no extra text. Keep the palette small (8–16 colours is usually enough) and
prefer long runs over many tiny ones.
"""

STYLE_DESCRIPTORS = {
    "realistic": "photorealistic, natural lighting, detailed, true-to-life",
    "artistic": "expressive, painterly, rich color, creative interpretation",
    "anime": "anime style, cel shading, vibrant colors, clean lines",
    "cyberpunk": "cyberpunk, neon lights, futuristic, high contrast",
    "minimal": "minimalist, clean, flat design, lots of negative space",
    "isometric": "isometric view, clean geometry, soft shadows",
    "pixel": "low-resolution pixel art, crisp pixels, retro",
    "watercolor": "soft watercolor washes, paper texture, translucent layers",
    "cartoon": "bold outlines, exaggerated shapes, saturated cartoon colors",
    "fantasy": "epic fantasy, magical atmosphere, dramatic lighting",
    "surreal": "surreal, dreamlike, impossible compositions, soft focus",
    "noir": "film noir, high contrast, deep shadows, monochrome mood",
    "pastel": "gentle pastel palette, soft light, airy and calm",
    "lowpoly": "low-poly geometric faceting, matte surfaces",
    "3d_render": "clean 3D render, studio lighting, smooth plastic-like surfaces",
    "vaporwave": "vaporwave, retro-futuristic, neon gradients, chrome",
    "gaming": "AAA game concept art, stylized realism, epic composition",
}


def get_prompt(style: str = "realistic") -> str:
    """Return a ready-to-use system prompt for a text LLM.

    Args:
        style: one of ``realistic`` (default), ``artistic``, ``anime``,
            ``cyberpunk``, ``minimal``, ``isometric``, ``pixel``,
            ``watercolor``, ``cartoon``, ``fantasy``, ``surreal``,
            ``noir``, ``pastel``, ``lowpoly``, ``3d_render``,
            ``vaporwave``, ``gaming``.

    Returns:
        A system prompt string that teaches the model to emit valid
        .llmage text in the requested style.
    """
    style = (style or "realistic").lower()
    descriptor = STYLE_DESCRIPTORS.get(style, STYLE_DESCRIPTORS["realistic"])

    return (
        "You are an expert procedural image artist that works exclusively in "
        f"the `.llmage` text format for {descriptor} images.\n\n"
        f"{FORMAT_RULES}\n"
    )
