from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import insert

from app.db.models import Holiday
from app.orchestration.schedule_utils import (
    get_holiday_dates,
    is_trading_day,
    should_run_daily,
)

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")


class FakeContext:
    def __init__(self, scheduled_execution_time):
        self.scheduled_execution_time = scheduled_execution_time


def _write_holidays(engine, dates) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(Holiday),
            [{"date": d, "label": "Test Holiday", "nature": "Fixe"} for d in dates],
        )


def test_is_trading_day_excludes_weekends():
    saturday = date(2026, 9, 5)
    sunday = date(2026, 9, 6)
    monday = date(2026, 9, 7)
    assert is_trading_day(saturday, set()) is False
    assert is_trading_day(sunday, set()) is False
    assert is_trading_day(monday, set()) is True


def test_is_trading_day_excludes_holidays():
    holiday = date(2026, 1, 1)
    assert is_trading_day(holiday, {holiday}) is False


@pytest.mark.postgres
def test_get_holiday_dates_returns_empty_set_without_rows(pg_engine):
    assert get_holiday_dates(pg_engine) == set()


@pytest.mark.postgres
def test_get_holiday_dates_reads_holidays_table(pg_engine):
    _write_holidays(pg_engine, [date(2026, 1, 1)])
    assert get_holiday_dates(pg_engine) == {date(2026, 1, 1)}


@pytest.mark.postgres
def test_should_run_daily_skips_weekend(pg_engine, monkeypatch):
    monkeypatch.setattr("app.orchestration.schedule_utils.get_engine", lambda: pg_engine)
    context = FakeContext(datetime(2026, 9, 5, 18, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_daily(context) is False


@pytest.mark.postgres
def test_should_run_daily_runs_on_trading_weekday(pg_engine, monkeypatch):
    monkeypatch.setattr("app.orchestration.schedule_utils.get_engine", lambda: pg_engine)
    context = FakeContext(datetime(2026, 9, 7, 18, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_daily(context) is True


@pytest.mark.postgres
def test_should_run_daily_skips_holiday(pg_engine, monkeypatch):
    monkeypatch.setattr("app.orchestration.schedule_utils.get_engine", lambda: pg_engine)
    _write_holidays(pg_engine, [date(2026, 9, 7)])
    context = FakeContext(datetime(2026, 9, 7, 18, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_daily(context) is False
