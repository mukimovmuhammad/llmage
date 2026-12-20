"""llmimg — images ⇄ .llmage text format.

Converts photos into a compact, LLM-readable text format and back:

    >>> data = llmimg.encode("photo.jpg", size=(64, 64), colors=16)
    >>> img  = llmimg.decode(data, upscale=8, output_path="result.png")
    >>> prompt = llmimg.get_prompt("realistic")
    >>> report = llmimg.validate(data)      # errors / warnings / stats
    >>> clean = llmimg.normalize(data)      # canonical one-line .llmage

Format 1.1 adds material textures (``*g`` ``*f`` ``*w`` ``*b`` ``*s``),
alpha (``#rrggbbaa``), ``;``-separated animation frames and ``R:`` macros.
"""

from .animation import encode_animation
from .decoder import decode, decode_animation
from .encoder import encode
from .format import LlmageParseError
from .prompts import get_prompt
from .quality import QualityReport, compare
from .validator import ValidationReport, normalize, validate

__version__ = "0.2.0"

__all__ = [
    "encode",
    "encode_animation",
    "decode",
    "decode_animation",
    "get_prompt",
    "validate",
    "normalize",
    "compare",
    "LlmageParseError",
    "ValidationReport",
    "QualityReport",
    "__version__",
]
