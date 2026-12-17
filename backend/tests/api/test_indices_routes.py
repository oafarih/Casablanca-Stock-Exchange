from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import BulletinIndex


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(BulletinIndex),
            [
                {"date": date(2026, 12, 16), "asset": "MASI", "close": 100.0},
                {"date": date(2026, 12, 17), "asset": "MASI", "close": 102.0},
                {"date": date(2026, 12, 17), "asset": "MASI BANQUES", "close": 50.0},
            ],
        )


@pytest.mark.postgres
def test_indices_lists_every_index(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/indices")

    assert response.status_code == 200
    body = response.json()
    assert [(row["name"], row["group"]) for row in body] == [("MASI", "broad"), ("MASI BANQUES", "sector")]
    assert body[0]["day_change"] == pytest.approx(2.0)


@pytest.mark.postgres
def test_history_takes_repeated_names(client, pg_engine):
    _seed(pg_engine)

    response = client.get(
        "/api/indices/history",
        params=[("names", "MASI"), ("names", "MASI BANQUES"), ("start", "2026-12-17")],
    )

    assert response.status_code == 200
    assert response.json() == [
        {"name": "MASI", "points": [{"date": "2026-12-17", "close": 102.0}]},
        {"name": "MASI BANQUES", "points": [{"date": "2026-12-17", "close": 50.0}]},
    ]


@pytest.mark.postgres
def test_history_needs_at_least_one_name(client):
    assert client.get("/api/indices/history").status_code == 422


@pytest.mark.postgres
def test_performance_over_a_range(client, pg_engine):
    _seed(pg_engine)

    response = client.get("/api/indices/performance", params={"start": "2026-12-16"})

    assert response.status_code == 200
    assert [(row["name"], row["pct_change"]) for row in response.json()] == [
        ("MASI", pytest.approx(2.0)),
        ("MASI BANQUES", 0.0),
    ]
