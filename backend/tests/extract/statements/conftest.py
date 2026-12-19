import pymupdf
import pytest

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
PAGES = 2
TEXT_POSITION = (72, 100)


@pytest.fixture
def statement_pdf(tmp_path):
    path = tmp_path / "ADH.pdf"
    doc = pymupdf.open()
    for number in range(1, PAGES + 1):
        page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        page.insert_text(TEXT_POSITION, f"Bilan actif, page {number}")
    doc.save(path)
    doc.close()
    return path
