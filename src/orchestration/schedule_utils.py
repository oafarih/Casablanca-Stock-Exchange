from datetime import date, time
from zoneinfo import ZoneInfo

import duckdb

from src.constants import BUCKET_SCRAPED, ROOT_PATH
from src.scrape.scrape_holidays import FACT_HOLIDAYS, HOLIDAYS_KEY
from src.scrape.scrape_holidays import WAREHOUSE_NAME as HOLIDAYS_WAREHOUSE_NAME
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse

CASABLANCA_TZ = ZoneInfo("Africa/Casablanca")
LIVE_MARKET_START = time(9, 45)
LIVE_MARKET_END = time(15, 45)


def get_holiday_dates(client) -> set[date]:
    pull_warehouse(client, HOLIDAYS_WAREHOUSE_NAME, BUCKET_SCRAPED, key=HOLIDAYS_KEY)
    db_path = ROOT_PATH / "data" / "warehouse" / f"{HOLIDAYS_WAREHOUSE_NAME}.duckdb"
    if not db_path.exists():
        return set()
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        rows = con.execute(f"SELECT date FROM {FACT_HOLIDAYS}").fetchall()
    finally:
        con.close()
    return {r[0] for r in rows}


def is_trading_day(day: date, holiday_dates: set[date]) -> bool:
    return day.weekday() < 5 and day not in holiday_dates


def should_run_daily(context) -> bool:
    today = context.scheduled_execution_time.astimezone(CASABLANCA_TZ).date()
    return is_trading_day(today, get_holiday_dates(get_client()))


def should_run_live(context) -> bool:
    now = context.scheduled_execution_time.astimezone(CASABLANCA_TZ)
    if not is_trading_day(now.date(), get_holiday_dates(get_client())):
        return False
    return LIVE_MARKET_START <= now.time() <= LIVE_MARKET_END
