from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import duckdb

from src.orchestration.schedule_utils import (
    get_holiday_dates,
    is_trading_day,
    should_run_daily,
    should_run_live,
)
from src.scrape.scrape_holidays import (
    FACT_HOLIDAYS,
    HOLIDAYS_KEY,
    WAREHOUSE_NAME,
    ensure_table,
)

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")


class FakeContext:
    def __init__(self, scheduled_execution_time):
        self.scheduled_execution_time = scheduled_execution_time


def _write_holidays(warehouse_path, dates) -> None:
    con = duckdb.connect(str(warehouse_path / f"{WAREHOUSE_NAME}.duckdb"))
    ensure_table(con)
    for d in dates:
        con.execute(
            f"INSERT INTO {FACT_HOLIDAYS} VALUES (?, ?, ?, ?, ?)",
            [d, "Test Holiday", "Fixe", True, datetime.now(UTC)],
        )
    con.close()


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


def test_get_holiday_dates_returns_empty_set_when_warehouse_missing(
        s3_client, warehouse_path
    ):
    assert get_holiday_dates(s3_client) == set()


def test_get_holiday_dates_reads_from_bucket(s3_client, warehouse_path):
    _write_holidays(warehouse_path, [date(2026, 1, 1)])
    s3_client.upload_file(
        str(warehouse_path / f"{WAREHOUSE_NAME}.duckdb"), "cse-scraped", HOLIDAYS_KEY
    )
    (warehouse_path / f"{WAREHOUSE_NAME}.duckdb").unlink()

    assert get_holiday_dates(s3_client) == {date(2026, 1, 1)}


def test_should_run_daily_skips_weekend(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = FakeContext(datetime(2026, 9, 5, 18, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_daily(context) is False


def test_should_run_daily_runs_on_trading_weekday(
        s3_client, warehouse_path, monkeypatch
    ):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = FakeContext(datetime(2026, 9, 7, 18, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_daily(context) is True


def test_should_run_daily_skips_holiday(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    _write_holidays(warehouse_path, [date(2026, 9, 7)])
    context = FakeContext(datetime(2026, 9, 7, 18, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_daily(context) is False


def test_should_run_live_within_window_on_trading_day(
        s3_client, warehouse_path, monkeypatch
    ):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = FakeContext(datetime(2026, 9, 7, 12, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_live(context) is True


def test_should_run_live_at_window_boundaries(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    start = FakeContext(datetime(2026, 9, 7, 9, 30, tzinfo=CASABLANCA_TZ))
    end = FakeContext(datetime(2026, 9, 7, 15, 30, tzinfo=CASABLANCA_TZ))
    assert should_run_live(start) is True
    assert should_run_live(end) is True


def test_should_run_live_outside_window(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    before = FakeContext(datetime(2026, 9, 7, 9, 15, tzinfo=CASABLANCA_TZ))
    after = FakeContext(datetime(2026, 9, 7, 15, 45, tzinfo=CASABLANCA_TZ))
    assert should_run_live(before) is False
    assert should_run_live(after) is False


def test_should_run_live_skips_weekend(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = FakeContext(datetime(2026, 9, 5, 12, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_live(context) is False


def test_should_run_live_skips_holiday(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    _write_holidays(warehouse_path, [date(2026, 9, 7)])
    context = FakeContext(datetime(2026, 9, 7, 12, 0, tzinfo=CASABLANCA_TZ))
    assert should_run_live(context) is False
