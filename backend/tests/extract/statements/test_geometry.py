import pymupdf

from app.extract.statements.geometry import CROP_MARGIN, Box, clip_rect


def bounds(rect: pymupdf.Rect) -> tuple[float, float, float, float]:
    return (rect.x0, rect.y0, rect.x1, rect.y1)


def test_clip_rect_keeps_the_box_without_a_margin():
    rect = clip_rect(Box(1, 6, 80, 285, 280), margin=0)
    assert isinstance(rect, pymupdf.Rect)
    assert bounds(rect) == (6, 80, 285, 280)


def test_clip_rect_widens_the_box_by_the_default_margin():
    assert CROP_MARGIN == 3
    assert bounds(clip_rect(Box(1, 6, 80, 285, 280))) == (3, 77, 288, 283)


def test_clip_rect_never_goes_below_zero():
    rect = clip_rect(Box(1, 1, 1, 285, 280))
    assert (rect.x0, rect.y0) == (0, 0)
