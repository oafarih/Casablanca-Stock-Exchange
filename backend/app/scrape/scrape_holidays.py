import json
import re
from datetime import UTC, datetime

import pandas as pd
import requests
import urllib3
from sqlalchemy import Connection, Engine, delete, extract

from app.constants import HEADERS_CSE
from app.db.models import Holiday
from app.db.ops import insert_frame
from app.db.session import get_engine
from app.log import logged

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HOLIDAYS_URL = "https://www.casablanca-bourse.com/market-data/jours-feries"

SETTINGS_JSON_RE = re.compile(
    r'data-drupal-selector="drupal-settings-json">(.*?)</script>', re.DOTALL
)

HOLIDAY_COLUMNS = ["date", "label", "nature", "is_confirmed", "scraped_at"]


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


def upsert_holidays(conn: Connection, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    years = [int(y) for y in pd.to_datetime(df["date"]).dt.year.unique()]
    conn.execute(delete(Holiday).where(extract("year", Holiday.date).in_(years)))
    return insert_frame(conn, Holiday, df)


def fetch_holidays_html(session: requests.Session) -> str:
    r = session.get(HOLIDAYS_URL, headers=HEADERS_CSE, verify=False, timeout=15)
    r.raise_for_status()
    return r.text


@logged
def run(engine: Engine) -> int:
    scraped_at = datetime.now(UTC).replace(tzinfo=None)
    df = parse_holidays(fetch_holidays_html(requests.Session()), scraped_at)
    with engine.begin() as conn:
        return upsert_holidays(conn, df)


@logged
def main() -> None:
    run(get_engine())


if __name__ == "__main__":
    main()
