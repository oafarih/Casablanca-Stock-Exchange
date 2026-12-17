from datetime import date

import requests
import responses
from freezegun import freeze_time

from app.scrape.scrape_reports import download_file, scrape_daily


def _url(day: date) -> str:
    ym = day.strftime("%Y-%m")
    ymd = day.strftime("%Y%m%d")
    return f"https://www.casablanca-bourse.com/sites/default/files/bulletins/{ym}/fr/BCFR_{ymd}.pdf"


@responses.activate
def test_download_file_writes_pdf_to_folder(tmp_path):
    url = _url(date(2025, 1, 15))
    responses.add(
        responses.GET,
        url,
        body=b"%PDF-1.4 fake content",
        content_type="application/pdf",
    )
    path = tmp_path / "reports" / "2025-01-15_daily_report.pdf"

    assert download_file(url, path, requests.Session()) is True

    assert path.read_bytes() == b"%PDF-1.4 fake content"
    assert [p.name for p in path.parent.iterdir()] == [path.name]


@responses.activate
def test_download_file_skips_json_error_response(tmp_path):
    url = _url(date(2099, 1, 1))
    responses.add(responses.GET, url, json={"error": "not found"}, status=200)
    path = tmp_path / "reports" / "2099-01-01_daily_report.pdf"

    assert download_file(url, path, requests.Session()) is False

    assert not path.exists()


@responses.activate
def test_download_file_returns_none_on_http_error(tmp_path):
    url = _url(date(2025, 1, 15))
    responses.add(responses.GET, url, body=b"oops", status=500, content_type="text/html")
    path = tmp_path / "reports" / "2025-01-15_daily_report.pdf"

    assert download_file(url, path, requests.Session()) is None

    assert not path.exists()


@responses.activate
@freeze_time("2025-01-14")
def test_scrape_daily_skips_weekends_and_existing_files(tmp_path, monkeypatch):
    monkeypatch.setattr("app.scrape.scrape_reports.time.sleep", lambda seconds: None)
    reports_path = tmp_path / "reports"
    reports_path.mkdir()
    existing = reports_path / "2025-01-13_daily_report.pdf"
    existing.write_bytes(b"already there")
    responses.add(
        responses.GET,
        _url(date(2025, 1, 14)),
        body=b"%PDF fresh",
        content_type="application/pdf",
    )

    assert scrape_daily(date(2025, 1, 11), reports_path, requests.Session()) == 1

    assert [call.request.url for call in responses.calls] == [_url(date(2025, 1, 14))]
    assert existing.read_bytes() == b"already there"
    assert (reports_path / "2025-01-14_daily_report.pdf").read_bytes() == b"%PDF fresh"
