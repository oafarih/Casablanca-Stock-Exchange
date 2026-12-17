import argparse
from datetime import date, datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import Engine, select

from app.db.models import Holiday
from app.db.session import get_engine
from app.extract import extract_reports
from app.log import logged
from app.scrape import scrape_boursenews, scrape_holidays, scrape_reports
from app.transform import process_market

TIMEZONE = ZoneInfo("Africa/Casablanca")
DAILY_CRON = "0 18 * * *"
MONTHLY_CRON = "0 0 1 * *"
MISFIRE_GRACE_SECONDS = 3600


def get_holiday_dates(engine: Engine) -> set[date]:
    with engine.connect() as conn:
        return set(conn.execute(select(Holiday.date)).scalars())


def is_trading_day(day: date, holiday_dates: set[date]) -> bool:
    return day.weekday() < 5 and day not in holiday_dates


@logged(suppress=True)
def run_prices() -> int:
    scrape_reports.main()
    extracted = extract_reports.main()
    process_market.main()
    return extracted


@logged(suppress=True)
def run_news() -> None:
    scrape_boursenews.main()


@logged(suppress=True)
def daily_job(day: date | None = None) -> bool:
    day = day or datetime.now(TIMEZONE).date()
    if not is_trading_day(day, get_holiday_dates(get_engine())):
        return False
    run_prices()
    run_news()
    return True


@logged(suppress=True)
def monthly_job() -> None:
    scrape_holidays.main()


JOBS = {
    "daily": (daily_job, DAILY_CRON),
    "monthly": (monthly_job, MONTHLY_CRON),
}


@logged
def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone=TIMEZONE)
    for name, (job, cron) in JOBS.items():
        scheduler.add_job(
            job,
            CronTrigger.from_crontab(cron, timezone=TIMEZONE),
            id=name,
            coalesce=True,
            misfire_grace_time=MISFIRE_GRACE_SECONDS,
        )
    return scheduler


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("job", nargs="?", choices=sorted(JOBS))
    args = parser.parse_args(argv)
    if args.job:
        JOBS[args.job][0]()
        return
    build_scheduler().start()


if __name__ == "__main__":
    main()
