from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert

from app.api.deps import get_db_engine
from app.api.main import app
from app.db.models import BulletinIndex, MarketDaily


@pytest.fixture
def client(pg_engine):
    app.dependency_overrides[get_db_engine] = lambda: pg_engine
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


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
