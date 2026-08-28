from datetime import date

import requests
import responses
from freezegun import freeze_time

from src.scrape.scrape_cse import download_file, scrape_daily


@responses.activate
def test_download_file_uploads_pdf_to_bucket(s3_client):
    url = "https://www.casablanca-bourse.com/sites/default/files/bulletins/2025-01/fr/BCFR_20250115.pdf"
    responses.add(
        responses.GET,
        url,
        body=b"%PDF-1.4 fake content",
        content_type="application/pdf",
    )

    session = requests.Session()
    download_file(
        url, "daily_bulletins/2025-01-15_daily_report.pdf", session, s3_client
    )

    obj = s3_client.get_object(
        Bucket="cse-scraped", Key="daily_bulletins/2025-01-15_daily_report.pdf"
    )
    assert obj["Body"].read() == b"%PDF-1.4 fake content"


@responses.activate
def test_download_file_skips_json_error_response(s3_client):
    url = "https://www.casablanca-bourse.com/sites/default/files/bulletins/2099-01/fr/BCFR_20990101.pdf"
    responses.add(responses.GET, url, json={"error": "not found"}, status=200)

    session = requests.Session()
    download_file(
        url, "daily_bulletins/2099-01-01_daily_report.pdf", session, s3_client
    )

    listing = s3_client.list_objects_v2(Bucket="cse-scraped")
    assert listing.get("KeyCount", 0) == 0


@responses.activate
@freeze_time("2025-01-14")
def test_scrape_daily_skips_weekends_and_existing_keys(s3_client):
    existing_key = "daily_bulletins/2025-01-13_daily_report.pdf"
    s3_client.put_object(Bucket="cse-scraped", Key=existing_key, Body=b"already there")

    def make_url(day):
        ym = day.strftime("%Y-%m")
        ymd = day.strftime("%Y%m%d")
        return f"https://www.casablanca-bourse.com/sites/default/files/bulletins/{ym}/fr/BCFR_{ymd}.pdf"

    weekday_new = date(2025, 1, 14)
    responses.add(
        responses.GET,
        make_url(weekday_new),
        body=b"%PDF fresh",
        content_type="application/pdf",
    )

    session = requests.Session()
    scrape_daily(date(2025, 1, 13), s3_client, session)

    assert len(responses.calls) == 1
    assert responses.calls[0].request.url == make_url(weekday_new)

    listing = s3_client.list_objects_v2(Bucket="cse-scraped")
    keys = {obj["Key"] for obj in listing.get("Contents", [])}
    assert existing_key in keys
    assert "daily_bulletins/2025-01-14_daily_report.pdf" in keys
    assert "daily_bulletins/2025-01-18_daily_report.pdf" not in keys
