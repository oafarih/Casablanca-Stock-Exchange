from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import MarketDaily, MarketOrder
from app.services.assets import (
    asset_correlations,
    asset_daily,
    asset_detail,
    asset_trades,
    list_assets,
    symbol_exists,
    volume_profile,
)

DAY_1 = date(2026, 1, 5)
DAY_2 = date(2026, 1, 6)
DAY_3 = date(2026, 1, 7)


def _day(day, asset, symbol, close, market_cap, mad, pct_change=0.0, weight=None) -> dict:
    return {
        "date": day,
        "asset": asset,
        "symbol": symbol,
        "sector": "Banks",
        "close": close,
        "market_capitalization": market_cap,
        "mad": mad,
        "pct_change": pct_change,
        "market_cap_dominance": weight,
    }


def _order(day, asset, price, value, market="Central") -> dict:
    return {
        "date": day,
        "asset": asset,
        "price": price,
        "quantity": value / price,
        "quantity_mad": value,
        "number_of_contracts": 1.0,
        "market": market,
    }


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                _day(DAY_1, "ATTIJARIWAFA BANK", "ATW", 100.0, 1000.0, 50),
                _day(DAY_2, "ATTIJARIWAFA BANK", "ATW", 110.0, 1100.0, 0, 0.1, 0.5),
                _day(DAY_3, "ATTIJARIWAFA BANK", "ATW", 99.0, 990.0, 80, -0.1, 0.45),
                _day(DAY_2, "ITISSALAT AL-MAGHRIB", "IAM", 120.0, 1200.0, 10),
                _day(DAY_3, "ITISSALAT AL-MAGHRIB", "IAM", 121.2, 1212.0, 20, 0.01),
                _day(DAY_1, "OLD CO", "OLD", 5.0, 5000.0, 1),
                _day(DAY_3, "NO SYMBOL", None, 1.0, 1.0, 1),
            ],
        )
        conn.execute(
            insert(MarketOrder),
            [
                _order(DAY_1, "ATTIJARIWAFA BANK", 100.0, 30.0),
                _order(DAY_1, "ATTIJARIWAFA BANK", 120.0, 20.0, "Bloc"),
                _order(DAY_3, "ATTIJARIWAFA BANK", 99.0, 50.0),
                _order(DAY_3, "ATTIJARIWAFA BANK", 98.0, 30.0),
                _order(DAY_3, "ITISSALAT AL-MAGHRIB", 121.2, 20.0),
            ],
        )


@pytest.mark.postgres
def test_list_assets_returns_the_latest_row_per_symbol_by_market_cap(pg_engine):
    _seed(pg_engine)

    rows = list_assets(pg_engine)

    assert [row["symbol"] for row in rows] == ["OLD", "IAM", "ATW"]
    assert rows[1] == {
        "symbol": "IAM",
        "name": "ITISSALAT AL-MAGHRIB",
        "sector": "Banks",
        "date": DAY_3,
        "close": 121.2,
        "pct_change": 1.0,
        "market_cap": 1212.0,
        "traded_value": 20.0,
        "listed": True,
    }
    assert rows[0]["listed"] is False


@pytest.mark.postgres
def test_list_assets_is_empty_without_data(pg_engine):
    assert list_assets(pg_engine) == []


@pytest.mark.postgres
def test_asset_daily_returns_one_symbol_in_date_order_within_the_range(pg_engine):
    _seed(pg_engine)

    rows = asset_daily(pg_engine, "ATW", start=DAY_2)

    assert [(row["date"], row["close"], row["traded_value"]) for row in rows] == [
        (DAY_2, 110.0, 0.0),
        (DAY_3, 99.0, 80.0),
    ]
    assert rows[-1]["market_weight"] == 45.0


@pytest.mark.postgres
def test_asset_detail_compares_the_last_two_days(pg_engine):
    _seed(pg_engine)

    detail = asset_detail(pg_engine, "ATW")

    assert detail["name"] == "ATTIJARIWAFA BANK"
    assert (detail["first_date"], detail["date"], detail["listed"]) == (DAY_1, DAY_3, True)
    assert detail["market_weight"] == 45.0
    assert detail["close"]["previous"] == 110.0
    assert detail["close"]["pct_change"] == pytest.approx(-10.0)
    assert detail["traded_value"] == {
        "date": DAY_3,
        "value": 80.0,
        "previous": 0.0,
        "pct_change": None,
    }


@pytest.mark.postgres
def test_asset_detail_is_none_for_an_unknown_symbol(pg_engine):
    _seed(pg_engine)

    assert asset_detail(pg_engine, "NOPE") is None
    assert symbol_exists(pg_engine, "NOPE") is False
    assert symbol_exists(pg_engine, "ATW") is True


@pytest.mark.postgres
def test_asset_trades_defaults_to_the_latest_day_with_trades(pg_engine):
    _seed(pg_engine)

    result = asset_trades(pg_engine, "ATW")

    assert result["date"] == DAY_3
    assert [(trade["price"], trade["value"]) for trade in result["trades"]] == [
        (98.0, 30.0),
        (99.0, 50.0),
    ]


@pytest.mark.postgres
def test_asset_trades_reads_the_requested_day_for_every_market(pg_engine):
    _seed(pg_engine)

    result = asset_trades(pg_engine, "ATW", DAY_1)

    assert [(trade["market"], trade["price"]) for trade in result["trades"]] == [
        ("Bloc", 120.0),
        ("Central", 100.0),
    ]
    assert asset_trades(pg_engine, "ATW", DAY_2) == {"date": DAY_2, "trades": []}


@pytest.mark.postgres
def test_asset_trades_without_any_trades_or_symbol(pg_engine):
    _seed(pg_engine)

    assert asset_trades(pg_engine, "OLD") == {"date": None, "trades": []}
    assert asset_trades(pg_engine, "NOPE") is None


@pytest.mark.postgres
def test_volume_profile_sums_traded_value_into_equal_price_bins(pg_engine):
    _seed(pg_engine)

    bins = volume_profile(pg_engine, "ATW", bins=2)

    assert bins == [
        {"low": 98.0, "high": 109.0, "traded_value": 110.0},
        {"low": 109.0, "high": 120.0, "traded_value": 20.0},
    ]


@pytest.mark.postgres
def test_volume_profile_with_a_single_price_or_no_trades(pg_engine):
    _seed(pg_engine)

    assert volume_profile(pg_engine, "IAM") == [
        {"low": 121.2, "high": 121.2, "traded_value": 20.0},
    ]
    assert volume_profile(pg_engine, "ATW", start=DAY_2, end=DAY_2) == []
    assert volume_profile(pg_engine, "NOPE") is None


def _returns(symbol, changes) -> list[dict]:
    return [
        {"date": date(2026, 2, 1 + index), "asset": symbol, "symbol": symbol, "pct_change": change}
        for index, change in enumerate(changes)
    ]


@pytest.mark.postgres
def test_asset_correlations_rank_other_symbols_by_correlation_of_daily_changes(pg_engine):
    base = [0.01 * ((index * 7) % 5 - 2) for index in range(25)]
    with pg_engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            _returns("X", base)
            + _returns("SAME", base)
            + _returns("HALF", [change / 2 + 0.001 * (index % 3) for index, change in enumerate(base)])
            + _returns("OPP", [-change for change in base])
            + _returns("FLAT", [0.0] * 25)
            + _returns("SHORT", base[:10]),
        )

    rows = asset_correlations(pg_engine, "X")
    trimmed = asset_correlations(pg_engine, "X", top=1)

    assert [row["symbol"] for row in rows] == ["SAME", "HALF", "OPP"]
    assert rows[0]["correlation"] == pytest.approx(1.0)
    assert rows[2]["correlation"] == pytest.approx(-1.0)
    assert rows[0]["days"] == 25
    assert [row["symbol"] for row in trimmed] == ["SAME", "OPP"]


@pytest.mark.postgres
def test_asset_correlations_for_an_unknown_symbol(pg_engine):
    assert asset_correlations(pg_engine, "NOPE") is None
