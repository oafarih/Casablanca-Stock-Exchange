from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import MarketDaily, MarketOrder


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                {
                    "date": date(2026, 1, 5),
                    "asset": "ATTIJARIWAFA BANK",
                    "symbol": "ATW",
                    "sector": "Banks",
                    "close": 100.0,
                    "market_capitalization": 1000.0,
                    "mad": 50,
                    "transactions": 3,
                },
                {
                    "date": date(2026, 1, 6),
                    "asset": "ATTIJARIWAFA BANK",
                    "symbol": "ATW",
                    "sector": "Banks",
                    "close": 105.0,
                    "market_capitalization": 1050.0,
                    "mad": 60,
                    "transactions": 4,
                },
            ],
        )
        conn.execute(
            insert(MarketOrder),
            [
                {
                    "date": date(2026, 1, 6),
                    "asset": "ATTIJARIWAFA BANK",
                    "price": 105.0,
                    "quantity": 2.0,
                    "quantity_mad": 210.0,
                    "number_of_contracts": 1.0,
                    "market": "Central",
                },
            ],
        )


@pytest.mark.postgres
def test_assets_lists_every_symbol(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/assets")

    assert response.status_code == 200
    assert [row["symbol"] for row in response.json()] == ["ATW"]


@pytest.mark.postgres
def test_asset_detail(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/assets/ATW")

    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["date"], body["listed"]) == ("ATTIJARIWAFA BANK", "2026-01-06", True)
    assert body["close"]["pct_change"] == pytest.approx(5.0)


@pytest.mark.postgres
@pytest.mark.parametrize("path", ["", "/daily", "/trades", "/volume-profile", "/correlations"])
def test_unknown_symbol_is_404(client, pg_engine, path):
    _seed(pg_engine)

    response = client.get(f"/api/assets/NOPE{path}")

    assert response.status_code == 404


@pytest.mark.postgres
def test_asset_daily_filters_by_start(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/assets/ATW/daily", params={"start": "2026-01-06"})

    assert response.status_code == 200
    assert [(row["date"], row["close"], row["transactions"]) for row in response.json()] == [
        ("2026-01-06", 105.0, 4),
    ]


@pytest.mark.postgres
def test_asset_trades_for_a_day(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/assets/ATW/trades", params={"day": "2026-01-06"})

    assert response.status_code == 200
    assert response.json() == {
        "date": "2026-01-06",
        "trades": [
            {"market": "Central", "price": 105.0, "quantity": 2.0, "value": 210.0, "contracts": 1.0},
        ],
    }


@pytest.mark.postgres
def test_volume_profile_rejects_zero_bins(client):
    response = client.get("/api/assets/ATW/volume-profile", params={"bins": 0})

    assert response.status_code == 422


@pytest.mark.postgres
def test_asset_correlations_needs_enough_common_days(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/assets/ATW/correlations")

    assert response.status_code == 200
    assert response.json() == []
    assert client.get("/api/assets/ATW/correlations", params={"top": 0}).status_code == 422
