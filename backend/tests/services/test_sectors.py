from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import MarketDaily
from app.services.sectors import sector_returns, sector_shares

DAY_1 = date(2026, 1, 5)
DAY_2 = date(2026, 1, 6)
CLOSES = {
    "A": ("Banques", 10, [10.0, 10.0, 11.0, 12.0, 9.0]),
    "B": ("Banques", 5, [20.0, 20.0, 20.0, 22.0, 22.0]),
    "C": ("Mines", 6, [None, 50.0, 55.0, 55.0, 66.0]),
}
DATES = [date(2025, 12, 30), date(2025, 12, 31), date(2026, 1, 2), DAY_1, DAY_2]


def _share_row(day, asset, sector, market_cap, mad) -> dict:
    return {"date": day, "asset": asset, "sector": sector, "market_capitalization": market_cap, "mad": mad}


def _seed_shares(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                _share_row(date(2026, 1, 2), "A", "Banques", 999.0, 999),
                _share_row(DAY_1, "A", "Banques", 100.0, 10),
                _share_row(DAY_1, "B", "Banques", 100.0, 30),
                _share_row(DAY_1, "C", "Mines", 200.0, 60),
                _share_row(DAY_2, "A", "Banques", 120.0, 20),
                _share_row(DAY_2, "B", "Banques", 80.0, 0),
                _share_row(DAY_2, "C", "Mines", 300.0, 80),
                _share_row(DAY_2, "D", None, 1000.0, 1000),
            ],
        )


def _seed_returns(engine) -> None:
    rows = []
    for asset, (sector, shares, closes) in CLOSES.items():
        for day, close in zip(DATES, closes, strict=True):
            if close is not None:
                rows.append(
                    {
                        "date": day,
                        "asset": asset,
                        "sector": sector,
                        "close": close,
                        "market_capitalization": close * shares,
                    }
                )
    with engine.begin() as conn:
        conn.execute(insert(MarketDaily), rows)


def _values(grid) -> dict:
    return {row["sector"]: [None if v is None else round(v, 4) for v in row["values"]] for row in grid["rows"]}


@pytest.mark.postgres
def test_sector_shares_of_market_cap_over_the_last_sessions(pg_engine):
    _seed_shares(pg_engine)

    grid = sector_shares(pg_engine, "market_cap", sessions=2)

    assert grid["dates"] == [DAY_1, DAY_2]
    assert [row["sector"] for row in grid["rows"]] == ["Mines", "Banques"]
    assert _values(grid) == {"Mines": [50.0, 60.0], "Banques": [50.0, 40.0]}


@pytest.mark.postgres
def test_sector_shares_of_traded_value(pg_engine):
    _seed_shares(pg_engine)

    grid = sector_shares(pg_engine, "traded_value", sessions=2)

    assert _values(grid) == {"Mines": [60.0, 80.0], "Banques": [40.0, 20.0]}


@pytest.mark.postgres
def test_sector_grids_are_empty_without_data(pg_engine):
    assert sector_shares(pg_engine, "market_cap") == {"dates": [], "rows": []}
    assert sector_returns(pg_engine) == {"dates": [], "rows": []}


@pytest.mark.postgres
def test_sector_daily_returns_equal_and_market_cap_weighted(pg_engine):
    _seed_returns(pg_engine)

    equal = sector_returns(pg_engine, sessions=3)
    weighted = sector_returns(pg_engine, sessions=3, weighting="market_cap")

    assert equal["dates"] == [date(2026, 1, 2), DAY_1, DAY_2]
    assert [row["sector"] for row in equal["rows"]] == ["Mines", "Banques"]
    assert _values(equal) == {"Mines": [10.0, 0.0, 20.0], "Banques": [5.0, 9.5455, -12.5]}
    assert _values(weighted)["Banques"][2] == round(-0.25 * 90 / 200 * 100, 4)


@pytest.mark.postgres
def test_sector_year_to_date_returns_start_from_the_last_close_of_the_previous_year(pg_engine):
    _seed_returns(pg_engine)

    grid = sector_returns(pg_engine, sessions=3, period="ytd")

    assert _values(grid) == {"Mines": [10.0, 10.0, 32.0], "Banques": [5.0, 15.0, 0.0]}


@pytest.mark.postgres
def test_sector_month_to_date_returns_need_the_previous_month(pg_engine):
    _seed_returns(pg_engine)

    grid = sector_returns(pg_engine, sessions=4, period="mtd")

    assert _values(grid) == {"Mines": [None, 10.0, 10.0, 32.0], "Banques": [None, 5.0, 15.0, 0.0]}


@pytest.mark.postgres
def test_sector_five_day_returns_need_five_earlier_sessions(pg_engine):
    _seed_returns(pg_engine)

    grid = sector_returns(pg_engine, sessions=1, period="5d")

    assert _values(grid) == {"Mines": [None], "Banques": [None]}
