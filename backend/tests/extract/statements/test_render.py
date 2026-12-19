import pytest

from app.extract.statements.geometry import CROP_MARGIN, Box
from app.extract.statements.render import (
    CROP_DPI,
    PAGE_DPI,
    POINTS_PER_INCH,
    page_count,
    render_crops,
    render_page,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def png_size(png: bytes) -> tuple[int, int]:
    return int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")


def test_page_count(statement_pdf):
    assert page_count(statement_pdf) == 2


def test_render_page_returns_a_png_at_144_dpi(statement_pdf):
    png = render_page(statement_pdf, 1)
    zoom = PAGE_DPI / POINTS_PER_INCH
    assert png.startswith(PNG_MAGIC)
    assert png_size(png) == (round(595 * zoom), round(842 * zoom))


def test_render_page_rejects_a_page_outside_the_pdf(statement_pdf):
    with pytest.raises(ValueError):
        render_page(statement_pdf, 0)
    with pytest.raises(ValueError):
        render_page(statement_pdf, 3)


def test_render_crops_cuts_the_box_plus_the_margin_at_150_dpi(statement_pdf):
    [crop] = render_crops(statement_pdf, [Box(2, 65, 88, 543, 611)])
    zoom = CROP_DPI / POINTS_PER_INCH
    width, height = png_size(crop)
    assert crop.startswith(PNG_MAGIC)
    assert abs(width - (543 - 65 + 2 * CROP_MARGIN) * zoom) <= 1
    assert abs(height - (611 - 88 + 2 * CROP_MARGIN) * zoom) <= 1


def test_render_crops_keeps_two_boxes_on_the_same_page_apart(statement_pdf):
    crops = render_crops(statement_pdf, [Box(1, 65, 88, 543, 300), Box(1, 65, 300, 543, 611)])
    assert len(crops) == 2
    assert png_size(crops[0])[1] != png_size(crops[1])[1]


def test_render_crops_writes_no_file(statement_pdf, tmp_path):
    render_crops(statement_pdf, [Box(1, 65, 88, 543, 611), Box(2, 65, 88, 543, 611)])
    assert list(tmp_path.iterdir()) == [statement_pdf]


def test_render_crops_rejects_a_box_on_a_missing_page(statement_pdf):
    with pytest.raises(ValueError):
        render_crops(statement_pdf, [Box(5, 65, 88, 543, 611)])
