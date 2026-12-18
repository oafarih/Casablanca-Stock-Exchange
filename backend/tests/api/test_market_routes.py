from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert

from app.api.main import app
from app.db.models import BulletinIndex, MarketDaily


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(MarketDaily),
            [
                {"date": date(2026, 1, 5), "asset": "A", "market_capitalization": 400.0, "mad": 40},
                {"date": date(2026, 1, 6), "asset": "A", "market_capitalization": 440.0, "mad": 50},
            ],
        )
        conn.execute(
            insert(BulletinIndex),
            [
                {"date": date(2026, 1, 5), "asset": "MASI", "close": 1000.0},
                {"date": date(2026, 1, 6), "asset": "MASI", "close": 990.0},
            ],
        )


def test_health():
    with TestClient(app) as test_client:
        response = test_client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.postgres
def test_daily_returns_one_row_per_date(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/market/daily", params={"start": "2026-01-06"})

    assert response.status_code == 200
    assert response.json() == [
        {"date": "2026-01-06", "masi": 990.0, "market_cap": 440.0, "volume": 50.0},
    ]


@pytest.mark.postgres
def test_daily_rejects_a_bad_date(client):
    response = client.get("/api/market/daily", params={"start": "yesterday"})
    assert response.status_code == 422


@pytest.mark.postgres
def test_overview_returns_latest_changes(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/market/overview")

    assert response.status_code == 200
    body = response.json()
    assert body["date"] == "2026-01-06"
    assert body["masi"] == {
        "date": "2026-01-06",
        "value": 990.0,
        "previous": 1000.0,
        "pct_change": pytest.approx(-1.0),
    }
    assert body["volume"]["pct_change"] == pytest.approx(25.0)


@pytest.mark.postgres
def test_overview_is_404_without_data(client):
    response = client.get("/api/market/overview")
    assert response.status_code == 404


@pytest.mark.postgres
def test_market_activity_by_day(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/market/activity", params={"start": "2026-01-06"})

    assert response.status_code == 200
    body = response.json()
    assert [row["date"] for row in body] == ["2026-01-06"]
    assert body[0]["turnover"] == pytest.approx(50 / 440 * 100)


@pytest.mark.postgres
def test_market_concentration_by_week(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/market/concentration")

    assert response.status_code == 200
    assert response.json() == [{"week": "2026-01-05", "top_share": 100.0}]
    assert client.get("/api/market/concentration", params={"top": 21}).status_code == 422
