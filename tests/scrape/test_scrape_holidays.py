from datetime import UTC, date, datetime

import duckdb
import pandas as pd
import pytest
import responses

from src.scrape.scrape_holidays import (
    FACT_HOLIDAYS,
    HOLIDAYS_KEY,
    HOLIDAYS_URL,
    ensure_table,
    fetch_holidays_html,
    parse_holidays,
    run,
    upsert_holidays,
)

SCRAPED_AT = datetime(2026, 9, 2, 10, 56, tzinfo=UTC)


def _holiday(iso_date, label="Test Holiday", nature="Fixe", is_confirmed=True):
    return {
        "date": date.fromisoformat(iso_date),
        "label": label,
        "nature": nature,
        "is_confirmed": is_confirmed,
        "scraped_at": SCRAPED_AT,
    }


def test_parse_holidays_extracts_rows(fixtures_dir):
    html = (fixtures_dir / "holidays.html").read_text(encoding="utf-8")
    df = parse_holidays(html, SCRAPED_AT)

    assert len(df) == 3
    row = df.iloc[0]
    assert row["date"] == date(2026, 1, 1)
    assert row["label"] == "Nouvel An"
    assert row["nature"] == "Fixe"
    assert row["is_confirmed"] == True
    assert row["scraped_at"] == SCRAPED_AT

    unconfirmed = df.iloc[1]
    assert unconfirmed["label"] == "Aïd Al Fitr (J1)"
    assert unconfirmed["nature"] == "Lunaire"
    assert unconfirmed["is_confirmed"] == False


def test_parse_holidays_raises_when_settings_missing():
    with pytest.raises(ValueError):
        parse_holidays("<html><body>no settings here</body></html>", SCRAPED_AT)


def test_upsert_holidays_replaces_same_year_batch():
    con = duckdb.connect(":memory:")
    ensure_table(con)
    first_fetch = pd.DataFrame(
        [_holiday("2026-01-01"), _holiday("2026-03-20", is_confirmed=False)]
    )
    later_fetch = pd.DataFrame(
        [_holiday("2026-01-01"), _holiday("2026-03-20", is_confirmed=True)]
    )

    written_first = upsert_holidays(con, first_fetch)
    written_second = upsert_holidays(con, later_fetch)

    assert written_first == 2
    assert written_second == 2
    assert con.execute(f"SELECT COUNT(*) FROM {FACT_HOLIDAYS}").fetchone()[0] == 2
    confirmed = con.execute(
        f"SELECT is_confirmed FROM {FACT_HOLIDAYS} WHERE date = '2026-03-20'"
    ).fetchone()[0]
    assert confirmed is True
    con.close()


def test_upsert_holidays_preserves_other_years():
    con = duckdb.connect(":memory:")
    ensure_table(con)
    year_2026 = pd.DataFrame([_holiday("2026-01-01")])
    year_2027 = pd.DataFrame([_holiday("2027-01-01")])

    upsert_holidays(con, year_2026)
    upsert_holidays(con, year_2027)
    upsert_holidays(con, year_2026)

    rows = con.execute(f"SELECT date FROM {FACT_HOLIDAYS} ORDER BY 1").fetchall()
    assert [r[0] for r in rows] == [date(2026, 1, 1), date(2027, 1, 1)]
    con.close()


@responses.activate
def test_run_end_to_end_writes_rows_and_uploads_warehouse(
        s3_client, warehouse_path, fixtures_dir
    ):
    html = (fixtures_dir / "holidays.html").read_text(encoding="utf-8")
    responses.add(responses.GET, HOLIDAYS_URL, body=html, status=200)

    run(s3_client)

    con = duckdb.connect(str(warehouse_path / "holidays.duckdb"))
    count = con.execute(f"SELECT COUNT(*) FROM {FACT_HOLIDAYS}").fetchone()[0]
    con.close()
    assert count == 3

    head = s3_client.head_object(Bucket="cse-scraped", Key=HOLIDAYS_KEY)
    assert head["ContentLength"] > 0


@responses.activate
def test_fetch_holidays_html_returns_page_body():
    responses.add(responses.GET, HOLIDAYS_URL, body="<html>ok</html>", status=200)
    import requests

    session = requests.Session()
    assert fetch_holidays_html(session) == "<html>ok</html>"
