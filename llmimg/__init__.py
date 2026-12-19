"""llmimg — images ⇄ .llmage text format.

Converts photos into a compact, LLM-readable text format and back:

    >>> data = llmimg.encode("photo.jpg", size=(64, 64), colors=16)
    >>> img  = llmimg.decode(data, upscale=8, output_path="result.png")
    >>> prompt = llmimg.get_prompt("realistic")
"""

from .decoder import LlmageParseError, decode
from .encoder import encode
from .prompts import get_prompt

__version__ = "0.1.1"

__all__ = ["encode", "decode", "get_prompt", "LlmageParseError", "__version__"]
