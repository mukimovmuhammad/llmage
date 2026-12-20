"""llmimg.report — structured validation report."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List, Optional

__all__ = ["ValidationReport"]


@dataclass
class ValidationReport:
    """Result of :func:`llmimg.validate`: facts, errors and warnings."""

    ok: bool = False
    width: Optional[int] = None
    height: Optional[int] = None
    colors: int = 0
    rows: int = 0
    runs: int = 0
    chars: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    frames: int = 0
    macros: int = 0
    materials: List[str] = field(default_factory=list)
    has_alpha: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    def __bool__(self) -> bool:
        return self.ok

    def summary(self) -> str:
        if self.width is None:
            return f"INVALID ({len(self.errors)} errors)"
        status = "OK" if self.ok else "FAIL"
        frames = f", {self.frames} frames" if self.frames > 1 else ""
        alpha = ", alpha" if self.has_alpha else ""
        return (
            f"{status}: {self.width}x{self.height}, {self.colors} colours"
            f"{frames}{alpha}, {self.rows} rows, {self.runs} runs, "
            f"{self.chars} chars"
        )
