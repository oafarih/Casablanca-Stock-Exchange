from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import MarketDaily


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                {
                    "date": day,
                    "asset": asset,
                    "sector": sector,
                    "close": close,
                    "market_capitalization": close * 10,
                    "mad": 10,
                }
                for day, asset, sector, close in [
                    (date(2026, 1, 5), "A", "Banques", 10.0),
                    (date(2026, 1, 6), "A", "Banques", 11.0),
                    (date(2026, 1, 5), "C", "Mines", 30.0),
                    (date(2026, 1, 6), "C", "Mines", 30.0),
                ]
            ],
        )


@pytest.mark.postgres
@pytest.mark.parametrize(("path", "expected"), [("market-cap", [75.0, 73.1707]), ("traded-value", [50.0, 50.0])])
def test_sector_shares(client, pg_engine, path, expected):
    _seed(pg_engine)

    response = client.get(f"/api/sectors/{path}", params={"sessions": 2})

    assert response.status_code == 200
    body = response.json()
    assert body["dates"] == ["2026-01-05", "2026-01-06"]
    assert body["rows"][0]["sector"] == "Mines"
    assert body["rows"][0]["values"] == pytest.approx(expected, abs=1e-4)


@pytest.mark.postgres
def test_sector_returns(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/sectors/returns", params={"sessions": 1, "weighting": "market_cap"})

    assert response.status_code == 200
    assert response.json()["rows"] == [
        {"sector": "Mines", "values": [0.0]},
        {"sector": "Banques", "values": [pytest.approx(10.0)]},
    ]


@pytest.mark.postgres
@pytest.mark.parametrize("params", [{"period": "2d"}, {"weighting": "price"}, {"sessions": 0}, {"sessions": 251}])
def test_sector_returns_rejects_unknown_options(client, params):
    assert client.get("/api/sectors/returns", params=params).status_code == 422
