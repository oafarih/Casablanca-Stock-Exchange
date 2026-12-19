from pathlib import Path

import pymupdf

from app.extract.statements.geometry import Box, clip_rect

PAGE_DPI = 144
CROP_DPI = 150
POINTS_PER_INCH = 72
IMAGE_FORMAT = "png"


def _matrix(dpi: int) -> pymupdf.Matrix:
    zoom = dpi / POINTS_PER_INCH
    return pymupdf.Matrix(zoom, zoom)


def _page(doc: pymupdf.Document, number: int) -> pymupdf.Page:
    if not 1 <= number <= doc.page_count:
        raise ValueError(f"page {number} is outside 1..{doc.page_count}")
    return doc[number - 1]


def page_count(pdf_path: Path) -> int:
    with pymupdf.open(pdf_path) as doc:
        return doc.page_count


def render_page(pdf_path: Path, page: int, dpi: int = PAGE_DPI) -> bytes:
    with pymupdf.open(pdf_path) as doc:
        pixmap = _page(doc, page).get_pixmap(matrix=_matrix(dpi), colorspace=pymupdf.csRGB)
        return pixmap.tobytes(IMAGE_FORMAT)


def render_crops(pdf_path: Path, boxes: list[Box], dpi: int = CROP_DPI) -> list[bytes]:
    crops = []
    with pymupdf.open(pdf_path) as doc:
        for box in boxes:
            pixmap = _page(doc, box.page).get_pixmap(
                matrix=_matrix(dpi), clip=clip_rect(box), colorspace=pymupdf.csRGB
            )
            crops.append(pixmap.tobytes(IMAGE_FORMAT))
    return crops
