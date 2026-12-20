"""llmimg — images ⇄ .llmage text format.

Converts photos into a compact, LLM-readable text format and back:

    >>> data = llmimg.encode("photo.jpg", size=(64, 64), colors=16)
    >>> img  = llmimg.decode(data, upscale=8, output_path="result.png")
    >>> prompt = llmimg.get_prompt("realistic")
    >>> report = llmimg.validate(data)      # errors / warnings / stats
    >>> clean = llmimg.normalize(data)      # canonical one-line .llmage
"""

from .decoder import decode
from .encoder import encode
from .format import LlmageParseError
from .prompts import get_prompt
from .quality import QualityReport, compare
from .validator import ValidationReport, normalize, validate

__version__ = "0.2.0"

__all__ = [
    "encode",
    "decode",
    "get_prompt",
    "validate",
    "normalize",
    "compare",
    "LlmageParseError",
    "ValidationReport",
    "QualityReport",
    "__version__",
]
