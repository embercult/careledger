"""A word on a page image with its pixel box (origin top-left) and, for OCR, its line angle in degrees."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Word:
    id: str
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    angle: float = 0.0  # degrees of the word's top edge; negative = rising to the right (image y grows down)
    confidence: float | None = None

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2
