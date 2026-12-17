from datetime import UTC, date, datetime

import pandas as pd
import pytest
import responses
from sqlalchemy import select

from app.db.models import Holiday
from app.db.ops import count_rows
from app.scrape.scrape_holidays import (
    HOLIDAYS_URL,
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


@pytest.mark.postgres
def test_upsert_holidays_replaces_same_year_batch(pg_engine):
    first_fetch = pd.DataFrame(
        [_holiday("2026-01-01"), _holiday("2026-03-20", is_confirmed=False)]
    )
    later_fetch = pd.DataFrame(
        [_holiday("2026-01-01"), _holiday("2026-03-20", is_confirmed=True)]
    )

    with pg_engine.begin() as conn:
        written_first = upsert_holidays(conn, first_fetch)
        written_second = upsert_holidays(conn, later_fetch)

    assert written_first == 2
    assert written_second == 2
    with pg_engine.connect() as conn:
        assert count_rows(conn, Holiday) == 2
        confirmed = conn.execute(
            select(Holiday.is_confirmed).where(Holiday.date == date(2026, 3, 20))
        ).scalar_one()
    assert confirmed is True


@pytest.mark.postgres
def test_upsert_holidays_preserves_other_years(pg_engine):
    year_2026 = pd.DataFrame([_holiday("2026-01-01")])
    year_2027 = pd.DataFrame([_holiday("2027-01-01")])

    with pg_engine.begin() as conn:
        upsert_holidays(conn, year_2026)
        upsert_holidays(conn, year_2027)
        upsert_holidays(conn, year_2026)

    with pg_engine.connect() as conn:
        dates = conn.execute(select(Holiday.date).order_by(Holiday.date)).scalars().all()
    assert dates == [date(2026, 1, 1), date(2027, 1, 1)]


def test_upsert_holidays_skips_empty_frame():
    assert upsert_holidays(None, pd.DataFrame()) == 0


@pytest.mark.postgres
@responses.activate
def test_run_end_to_end_writes_rows(pg_engine, fixtures_dir):
    html = (fixtures_dir / "holidays.html").read_text(encoding="utf-8")
    responses.add(responses.GET, HOLIDAYS_URL, body=html, status=200)

    assert run(pg_engine) == 3

    with pg_engine.connect() as conn:
        assert count_rows(conn, Holiday) == 3
        scraped_at = conn.execute(select(Holiday.scraped_at)).scalars().first()
    assert scraped_at.tzinfo is None


@responses.activate
def test_fetch_holidays_html_returns_page_body():
    responses.add(responses.GET, HOLIDAYS_URL, body="<html>ok</html>", status=200)
    import requests

    session = requests.Session()
    assert fetch_holidays_html(session) == "<html>ok</html>"
