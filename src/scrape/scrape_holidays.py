import json
import logging
import re
from datetime import UTC, datetime

import duckdb
import pandas as pd
import requests
import urllib3

from src.constants import BUCKET_SCRAPED, HEADERS_CSE, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

WAREHOUSE_NAME = "holidays"
HOLIDAYS_KEY = "holidays/holidays.duckdb"
FACT_HOLIDAYS = "fact_holidays"
HOLIDAYS_URL = "https://www.casablanca-bourse.com/market-data/jours-feries"

SETTINGS_JSON_RE = re.compile(
    r'data-drupal-selector="drupal-settings-json">(.*?)</script>', re.DOTALL
)

HOLIDAY_COLUMNS = ["date", "label", "nature", "is_confirmed", "scraped_at"]

logger = logging.getLogger(__name__)


def ensure_table(con) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {FACT_HOLIDAYS} (
            date DATE,
            label VARCHAR,
            nature VARCHAR,
            is_confirmed BOOLEAN,
            scraped_at TIMESTAMP
        )
    """)


def parse_holidays(html: str, scraped_at: datetime) -> pd.DataFrame:
    match = SETTINGS_JSON_RE.search(html)
    if not match:
        raise ValueError("drupal-settings-json script tag not found in page")

    settings = json.loads(match.group(1))
    holidays = settings.get("boursenova", {}).get("holidays", [])

    rows = []
    for h in holidays:
        rows.append(
            {
                "date": pd.to_datetime(h.get("date")).date(),
                "label": (h.get("label") or {}).get("fr"),
                "nature": h.get("nature"),
                "is_confirmed": h.get("is_confirmed"),
                "scraped_at": scraped_at,
            }
        )

    return pd.DataFrame(rows, columns=HOLIDAY_COLUMNS)


def upsert_holidays(con, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    for year in pd.to_datetime(df["date"]).dt.year.unique():
        con.execute(
            f"DELETE FROM {FACT_HOLIDAYS} WHERE EXTRACT(YEAR FROM date) = ?",
            [int(year)],
        )
    con.execute(f"INSERT INTO {FACT_HOLIDAYS} SELECT * FROM df")
    return len(df)


def fetch_holidays_html(session: requests.Session) -> str:
    r = session.get(HOLIDAYS_URL, headers=HEADERS_CSE, verify=False, timeout=15)
    r.raise_for_status()
    return r.text


def run(client) -> None:
    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_SCRAPED, key=HOLIDAYS_KEY)
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
    )
    ensure_table(con)

    session = requests.Session()
    scraped_at = datetime.now(UTC)
    df = parse_holidays(fetch_holidays_html(session), scraped_at)
    written = upsert_holidays(con, df)
    con.close()

    if written:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_SCRAPED, key=HOLIDAYS_KEY)
        logger.info(
            f"Wrote {written} holiday row(s) -> {BUCKET_SCRAPED}/{HOLIDAYS_KEY}"
        )
    else:
        logger.info("No rows parsed — warehouse file not re-uploaded.")


def main() -> None:
    setup_logging("scrape_holidays")
    run(get_client())


if __name__ == "__main__":
    main()
