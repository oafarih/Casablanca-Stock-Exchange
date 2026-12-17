from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from dagster import build_schedule_context

from app.orchestration.definitions import (
    daily_job,
    daily_schedule,
    defs,
    monthly_job,
    monthly_schedule,
)

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")


def _selected_asset_names(job):
    resolved = job.resolve(asset_graph=defs.get_repository_def().asset_graph)
    return {k.to_user_string() for k in resolved.asset_layer.selected_asset_keys}


def test_defs_load_without_error():
    assert defs.get_repository_def() is not None


def test_monthly_job_selects_only_scrape_holidays():
    assert _selected_asset_names(monthly_job) == {"scrape_holidays"}


def test_daily_job_assets():
    assert _selected_asset_names(daily_job) == {
        "scrape_reports",
        "scrape_boursenews",
        "extract_reports",
        "process_market",
    }


def test_schedule_cron_expressions():
    assert daily_schedule.cron_schedule == "0 18 * * *"
    assert monthly_schedule.cron_schedule == "0 0 1 * *"


@pytest.mark.postgres
def test_daily_schedule_skips_weekend(pg_engine, monkeypatch):
    monkeypatch.setattr("app.orchestration.schedule_utils.get_engine", lambda: pg_engine)
    context = build_schedule_context(
        scheduled_execution_time=datetime(2026, 9, 5, 18, 0, tzinfo=CASABLANCA_TZ)
    )
    result = daily_schedule.evaluate_tick(context)
    assert result.run_requests == []


@pytest.mark.postgres
def test_daily_schedule_runs_on_trading_weekday(pg_engine, monkeypatch):
    monkeypatch.setattr("app.orchestration.schedule_utils.get_engine", lambda: pg_engine)
    context = build_schedule_context(
        scheduled_execution_time=datetime(2026, 9, 7, 18, 0, tzinfo=CASABLANCA_TZ)
    )
    result = daily_schedule.evaluate_tick(context)
    assert len(result.run_requests) == 1
