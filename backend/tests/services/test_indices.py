from datetime import date

import pytest
from sqlalchemy import insert

from app.db.models import BulletinIndex
from app.services.indices import index_history, list_indices, performance


def _close(day, name, close) -> dict:
    return {"date": day, "asset": name, "close": close}


def _seed(engine) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(BulletinIndex),
            [
                _close(date(2025, 12, 1), "MASI", 80.0),
                _close(date(2025, 12, 31), "MASI", 100.0),
                _close(date(2026, 11, 2), "MASI", 110.0),
                _close(date(2026, 12, 16), "MASI", 120.0),
                _close(date(2026, 12, 17), "MASI", 126.0),
                _close(date(2026, 12, 17), "MASI", 126.0),
                _close(date(2026, 11, 2), "MASI BANQUES", 50.0),
                _close(date(2026, 12, 17), "MASI BANQUES", 45.0),
                _close(date(2026, 12, 17), "MASI 20", 10.0),
                _close(date(2026, 12, 17), "MASI ESG", None),
            ],
        )


@pytest.mark.postgres
def test_list_indices_returns_the_latest_close_and_returns_in_constants_order(pg_engine):
    _seed(pg_engine)

    rows = list_indices(pg_engine)

    assert [row["name"] for row in rows] == ["MASI", "MASI 20", "MASI BANQUES"]
    masi = rows[0]
    assert (masi["group"], masi["date"], masi["close"]) == ("broad", date(2026, 12, 17), 126.0)
    assert masi["day_change"] == pytest.approx(5.0)
    assert masi["month_return"] == pytest.approx(126 / 110 * 100 - 100)
    assert masi["ytd_return"] == pytest.approx(26.0)
    assert masi["year_return"] == pytest.approx(57.5)
    assert rows[1]["day_change"] is None
    assert rows[2]["group"] == "sector"
    assert rows[2]["month_return"] == pytest.approx(-10.0)
    assert rows[2]["ytd_return"] is None


@pytest.mark.postgres
def test_list_indices_is_empty_without_data(pg_engine):
    assert list_indices(pg_engine) == []


@pytest.mark.postgres
def test_index_history_keeps_the_requested_order_and_range(pg_engine):
    _seed(pg_engine)

    history = index_history(pg_engine, ["MASI BANQUES", "MASI", "NOPE"], start=date(2026, 12, 1))

    assert history == [
        {"name": "MASI BANQUES", "points": [{"date": date(2026, 12, 17), "close": 45.0}]},
        {
            "name": "MASI",
            "points": [
                {"date": date(2026, 12, 16), "close": 120.0},
                {"date": date(2026, 12, 17), "close": 126.0},
            ],
        },
    ]


@pytest.mark.postgres
def test_performance_measures_from_the_last_close_before_the_range(pg_engine):
    _seed(pg_engine)

    rows = performance(pg_engine, start=date(2026, 11, 1))

    assert [(row["name"], row["start_date"], row["end_date"]) for row in rows] == [
        ("MASI", date(2025, 12, 31), date(2026, 12, 17)),
        ("MASI 20", date(2026, 12, 17), date(2026, 12, 17)),
        ("MASI BANQUES", date(2026, 11, 2), date(2026, 12, 17)),
    ]
    assert rows[0]["pct_change"] == pytest.approx(26.0)
    assert rows[1]["pct_change"] == 0.0
    assert rows[2]["pct_change"] == pytest.approx(-10.0)


@pytest.mark.postgres
def test_performance_over_all_history_and_an_empty_range(pg_engine):
    _seed(pg_engine)

    masi = performance(pg_engine)[0]

    assert (masi["start_date"], masi["pct_change"]) == (date(2025, 12, 1), pytest.approx(57.5))
    assert performance(pg_engine, start=date(2027, 1, 1)) == []
