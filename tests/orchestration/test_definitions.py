from datetime import datetime
from zoneinfo import ZoneInfo

from dagster import build_schedule_context

from src.orchestration.definitions import (
    daily_job,
    daily_schedule,
    defs,
    live_job,
    live_schedule,
    monthly_job,
    monthly_schedule,
)

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")


def _selected_asset_names(job):
    resolved = job.resolve(asset_graph=defs.get_repository_def().asset_graph)
    return {k.to_user_string() for k in resolved.asset_layer.selected_asset_keys}


def test_defs_load_without_error():
    assert defs.get_repository_def() is not None


def test_monthly_job_includes_scrape_holidays():
    assert _selected_asset_names(monthly_job) == {
        "scrape_financials",
        "extract_financials",
        "scrape_holidays",
    }


def test_daily_job_excludes_holidays_and_live_market():
    daily_names = _selected_asset_names(daily_job)
    assert "scrape_holidays" not in daily_names
    assert "scrape_live_market" not in daily_names


def test_live_job_selects_only_live_market():
    assert _selected_asset_names(live_job) == {"scrape_live_market"}


def test_schedule_cron_expressions():
    assert daily_schedule.cron_schedule == "0 18 * * *"
    assert monthly_schedule.cron_schedule == "0 0 1 * *"
    assert live_schedule.cron_schedule == "*/15 * * * *"


def test_daily_schedule_skips_weekend(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = build_schedule_context(
        scheduled_execution_time=datetime(2026, 9, 5, 18, 0, tzinfo=CASABLANCA_TZ)
    )
    result = daily_schedule.evaluate_tick(context)
    assert result.run_requests == []


def test_daily_schedule_runs_on_trading_weekday(
        s3_client, warehouse_path, monkeypatch
    ):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = build_schedule_context(
        scheduled_execution_time=datetime(2026, 9, 7, 18, 0, tzinfo=CASABLANCA_TZ)
    )
    result = daily_schedule.evaluate_tick(context)
    assert len(result.run_requests) == 1


def test_live_schedule_skips_outside_window(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = build_schedule_context(
        scheduled_execution_time=datetime(2026, 9, 7, 8, 0, tzinfo=CASABLANCA_TZ)
    )
    result = live_schedule.evaluate_tick(context)
    assert result.run_requests == []


def test_live_schedule_runs_within_window(s3_client, warehouse_path, monkeypatch):
    monkeypatch.setattr(
        "src.orchestration.schedule_utils.get_client", lambda: s3_client
    )
    context = build_schedule_context(
        scheduled_execution_time=datetime(2026, 9, 7, 12, 0, tzinfo=CASABLANCA_TZ)
    )
    result = live_schedule.evaluate_tick(context)
    assert len(result.run_requests) == 1
