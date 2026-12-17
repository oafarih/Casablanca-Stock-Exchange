from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, select

from app.db.models import Holiday
from app.db.session import get_engine

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")


def get_holiday_dates(engine: Engine) -> set[date]:
    with engine.connect() as conn:
        return set(conn.execute(select(Holiday.date)).scalars())


def is_trading_day(day: date, holiday_dates: set[date]) -> bool:
    return day.weekday() < 5 and day not in holiday_dates


def should_run_daily(context) -> bool:
    today = context.scheduled_execution_time.astimezone(CASABLANCA_TZ).date()
    return is_trading_day(today, get_holiday_dates(get_engine()))
