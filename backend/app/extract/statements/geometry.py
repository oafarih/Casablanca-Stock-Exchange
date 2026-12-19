from dataclasses import dataclass

import pymupdf

CROP_MARGIN = 3.0


@dataclass(frozen=True)
class Box:
    page: int
    x0: float
    y0: float
    x1: float
    y1: float


def clip_rect(box: Box, margin: float = CROP_MARGIN) -> pymupdf.Rect:
    return pymupdf.Rect(
        max(0.0, box.x0 - margin),
        max(0.0, box.y0 - margin),
        box.x1 + margin,
        box.y1 + margin,
    )
