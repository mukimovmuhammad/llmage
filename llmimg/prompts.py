"""llmimg.prompts — system prompts that teach text LLMs the .llmage format."""

from __future__ import annotations

__all__ = ["get_prompt", "FORMAT_RULES", "TREE_EXAMPLE", "LANDSCAPE_EXAMPLE"]

TREE_EXAMPLE = (
    "S:16x16|P:a=#87ceeb,b=#2d5a27,c=#7cb342,d=#4a3520|"
    "16a/16a/16a/4a8c4a/3a10c3a/2a12c*2a/1a14c*1a/"
    "1a6c*2b6c*1a/1a6c*2b6c*1a/1a14c*1a/"
    "2a2b8c*2b2a/3a2b6c*2b3a/4a2b4c2b4a/"
    "5a2b2c2b5a/7a2b7a/16a"
)

LANDSCAPE_EXAMPLE = (
    "S:24x12|P:a=#a8d8f0,b=#cfe8f8,c=#f4d03f,d=#6b8e6b,"
    "e=#3f6a3f,f=#7a5230,g=#d2b48c|"
    "24a~/24a~/10a~4c10a~/8a~1c6c1c8a~/6b~12d6b~/4b~16d4b~/"
    "2b~8e4e8e2b~/1b~22e1b~/24f/6f12g6f/2f6g8g6g2f/24f"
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
- Every row MUST contain exactly the grid width of pixels (counts in a row
  must sum to the width).
- Use lowercase/uppercase letters exactly as defined in the palette.

Modifiers (optional, one per run):
- `*` after the letter → high detail / texture: foliage, bark, grass, clouds,
  skin, stone. Example: `6c*`.
- `~` after the letter → smooth gradient, soft edges: sky, water, shadows,
  fog. Example: `10a~`.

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
