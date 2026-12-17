from datetime import date

import pytest
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import insert

from app import worker
from app.db.models import Holiday


def _write_holidays(engine, dates) -> None:
    with engine.begin() as conn:
        conn.execute(
            insert(Holiday),
            [{"date": d, "label": "Test Holiday", "nature": "Fixe"} for d in dates],
        )


@pytest.fixture
def calls(monkeypatch):
    seen = []
    for module, name in (
        (worker.scrape_reports, "scrape_reports"),
        (worker.extract_reports, "extract_reports"),
        (worker.process_market, "process_market"),
        (worker.scrape_boursenews, "scrape_boursenews"),
        (worker.scrape_holidays, "scrape_holidays"),
    ):
        monkeypatch.setattr(module, "main", lambda name=name: seen.append(name))
    return seen


def test_is_trading_day_excludes_weekends():
    assert worker.is_trading_day(date(2026, 9, 5), set()) is False
    assert worker.is_trading_day(date(2026, 9, 6), set()) is False
    assert worker.is_trading_day(date(2026, 9, 7), set()) is True


def test_is_trading_day_excludes_holidays():
    holiday = date(2026, 1, 1)
    assert worker.is_trading_day(holiday, {holiday}) is False


@pytest.mark.postgres
def test_get_holiday_dates_returns_empty_set_without_rows(pg_engine):
    assert worker.get_holiday_dates(pg_engine) == set()


@pytest.mark.postgres
def test_get_holiday_dates_reads_holidays_table(pg_engine):
    _write_holidays(pg_engine, [date(2026, 1, 1)])
    assert worker.get_holiday_dates(pg_engine) == {date(2026, 1, 1)}


@pytest.mark.postgres
def test_daily_job_runs_every_step_in_order_on_a_trading_day(pg_engine, monkeypatch, calls):
    monkeypatch.setattr(worker, "get_engine", lambda: pg_engine)

    assert worker.daily_job(date(2026, 9, 7)) is True

    assert calls == ["scrape_reports", "extract_reports", "process_market", "scrape_boursenews"]


@pytest.mark.postgres
def test_daily_job_skips_weekends_and_holidays(pg_engine, monkeypatch, calls):
    monkeypatch.setattr(worker, "get_engine", lambda: pg_engine)
    _write_holidays(pg_engine, [date(2026, 9, 7)])

    assert worker.daily_job(date(2026, 9, 5)) is False
    assert worker.daily_job(date(2026, 9, 7)) is False

    assert calls == []


@pytest.mark.postgres
def test_daily_job_still_scrapes_news_when_prices_fail(pg_engine, monkeypatch, calls):
    monkeypatch.setattr(worker, "get_engine", lambda: pg_engine)

    def broken_extract():
        calls.append("extract_reports")
        raise RuntimeError("bad pdf")

    monkeypatch.setattr(worker.extract_reports, "main", broken_extract)

    assert worker.daily_job(date(2026, 9, 7)) is True

    assert calls == ["scrape_reports", "extract_reports", "scrape_boursenews"]


def test_monthly_job_scrapes_holidays(calls):
    worker.monthly_job()
    assert calls == ["scrape_holidays"]


def test_build_scheduler_registers_both_jobs_in_casablanca_time():
    scheduler = worker.build_scheduler()
    jobs = {job.id: job for job in scheduler.get_jobs()}

    assert set(jobs) == {"daily", "monthly"}
    for job_id, cron in (("daily", worker.DAILY_CRON), ("monthly", worker.MONTHLY_CRON)):
        trigger = jobs[job_id].trigger
        assert isinstance(trigger, CronTrigger)
        assert str(trigger) == str(CronTrigger.from_crontab(cron, timezone=worker.TIMEZONE))
        assert str(trigger.timezone) == "Africa/Casablanca"


def test_main_runs_one_job_when_named(calls):
    worker.main(["monthly"])
    assert calls == ["scrape_holidays"]


def test_main_rejects_unknown_job():
    with pytest.raises(SystemExit):
        worker.main(["weekly"])
