from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import BulletinIndex, MarketDaily
from app.services.market import (
    concentration,
    daily_market,
    latest_change,
    market_activity,
    overview,
)


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                {"date": date(2026, 1, 5), "asset": "A", "market_capitalization": 100.0, "mad": 10},
                {"date": date(2026, 1, 5), "asset": "B", "market_capitalization": 300.0, "mad": 30},
                {"date": date(2026, 1, 6), "asset": "A", "market_capitalization": 110.0, "mad": 5},
                {"date": date(2026, 1, 6), "asset": "B", "market_capitalization": 330.0, "mad": None},
                {"date": date(2026, 1, 7), "asset": "A", "market_capitalization": 121.0, "mad": 12},
            ],
        )
        conn.execute(
            insert(BulletinIndex),
            [
                {"date": date(2026, 1, 2), "asset": "MASI", "close": 900.0},
                {"date": date(2026, 1, 5), "asset": "MASI", "close": 1000.0},
                {"date": date(2026, 1, 5), "asset": "MASI 20", "close": 50.0},
                {"date": date(2026, 1, 6), "asset": "MASI", "close": 1010.0},
            ],
        )


@pytest.mark.postgres
def test_daily_market_sums_assets_and_joins_masi_by_date(pg_engine):
    _seed(pg_engine)

    rows = daily_market(pg_engine)

    assert rows == [
        {"date": date(2026, 1, 2), "masi": 900.0, "market_cap": None, "volume": None},
        {"date": date(2026, 1, 5), "masi": 1000.0, "market_cap": 400.0, "volume": 40.0},
        {"date": date(2026, 1, 6), "masi": 1010.0, "market_cap": 440.0, "volume": 5.0},
        {"date": date(2026, 1, 7), "masi": None, "market_cap": 121.0, "volume": 12.0},
    ]


@pytest.mark.postgres
def test_daily_market_filters_by_date_range(pg_engine):
    _seed(pg_engine)

    rows = daily_market(pg_engine, start=date(2026, 1, 5), end=date(2026, 1, 6))

    assert [row["date"] for row in rows] == [date(2026, 1, 5), date(2026, 1, 6)]


@pytest.mark.postgres
def test_daily_market_is_empty_without_data(pg_engine):
    assert daily_market(pg_engine) == []


def test_latest_change_uses_the_last_two_known_values():
    rows = [
        {"date": date(2026, 1, 5), "masi": 1000.0},
        {"date": date(2026, 1, 6), "masi": 1010.0},
        {"date": date(2026, 1, 7), "masi": None},
    ]

    change = latest_change(rows, "masi")

    assert change == {
        "date": date(2026, 1, 6),
        "value": 1010.0,
        "previous": 1000.0,
        "pct_change": pytest.approx(1.0),
    }


def test_latest_change_without_history():
    assert latest_change([{"date": date(2026, 1, 5), "masi": 5.0}], "masi") == {
        "date": date(2026, 1, 5),
        "value": 5.0,
        "previous": None,
        "pct_change": None,
    }
    assert latest_change([{"date": date(2026, 1, 5), "masi": None}], "masi") is None


@pytest.mark.postgres
def test_overview_reports_latest_values_and_changes(pg_engine):
    _seed(pg_engine)

    result = overview(pg_engine)

    assert result["date"] == date(2026, 1, 7)
    assert result["masi"]["value"] == 1010.0
    assert result["masi"]["pct_change"] == pytest.approx(1.0)
    assert result["market_cap"]["value"] == 121.0
    assert result["market_cap"]["pct_change"] == pytest.approx((121 - 440) / 440 * 100)
    assert result["volume"]["date"] == date(2026, 1, 7)


@pytest.mark.postgres
def test_overview_is_none_without_data(pg_engine):
    assert overview(pg_engine) is None


def _stock(asset, pct_change, mad, market_cap) -> dict:
    return {
        "date": date(2026, 1, 5),
        "asset": asset,
        "pct_change": pct_change,
        "mad": mad,
        "market_capitalization": market_cap,
    }


@pytest.mark.postgres
def test_market_activity_counts_movers_active_stocks_and_turnover(pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                _stock("A", 0.01, 200_000, 1e6),
                _stock("B", -0.02, 50_000, 3e6),
                _stock("C", 0.0, 0, 1e6),
                _stock("D", None, None, None),
            ],
        )

    rows = market_activity(pg_engine)

    assert len(rows) == 1
    row = rows[0]
    assert (row["advancers"], row["decliners"], row["unchanged"]) == (1, 1, 1)
    assert row["advancing_share"] == pytest.approx(25.0)
    assert row["active_share"] == pytest.approx(25.0)
    assert row["turnover"] == pytest.approx(5.0)


@pytest.mark.postgres
def test_market_activity_filters_by_date_range(pg_engine):
    _seed(pg_engine)

    rows = market_activity(pg_engine, start=date(2026, 1, 6), end=date(2026, 1, 6))

    assert [row["date"] for row in rows] == [date(2026, 1, 6)]
    assert rows[0]["turnover"] == pytest.approx(5 / 440 * 100)


@pytest.mark.postgres
def test_concentration_is_the_weekly_traded_share_of_the_largest_assets(pg_engine):
    _seed(pg_engine)

    one = concentration(pg_engine, top=1)
    two = concentration(pg_engine, top=2)

    assert [row["week"] for row in one] == [date(2026, 1, 5)]
    assert one[0]["top_share"] == pytest.approx(30 / 57 * 100)
    assert two[0]["top_share"] == pytest.approx(100.0)


@pytest.mark.postgres
def test_concentration_is_empty_without_data(pg_engine):
    assert concentration(pg_engine) == []
