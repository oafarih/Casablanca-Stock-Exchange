import logging
import time
from datetime import date, timedelta

import requests
import urllib3
from dateutil.relativedelta import relativedelta

from src.constants import BUCKET_SCRAPED, HEADERS_CSE
from src.logging_config import setup_logging
from src.storage.client import get_client, object_exists

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

DAILY_BULLETIN_KEY = lambda date_str: f"daily_bulletins/{date_str}_daily_report.pdf"

logger = logging.getLogger(__name__)


def download_file(url: str, key: str, session: requests.Session, client) -> bool:
    try:
        resp = session.get(
            url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False
        )
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.content.strip().startswith(b"{"):
            logger.debug(f"Doesn't exist: {key}")
            return False
        resp.raise_for_status()

        client.put_object(
            Bucket=BUCKET_SCRAPED,
            Key=key,
            Body=resp.content,
            ContentType="application/pdf",
        )

        size_kb = len(resp.content) / 1024
        logger.info(f"{key}  ({size_kb:.0f} KB)")

    except requests.HTTPError:
        logger.exception(f"HTTP error for {key}")

    except Exception:
        logger.exception(f"Failed {key}")


def scrape_daily(start_date: date, client, session: requests.Session) -> None:
    today = date.today()
    current = start_date

    logger.info(f"Scraping daily reports from {start_date} to {today}...")

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        date_str = current.strftime("%Y-%m-%d")
        key = DAILY_BULLETIN_KEY(date_str)

        if object_exists(client, BUCKET_SCRAPED, key):
            logger.debug(f"Already exists: {key}")
            current += timedelta(days=1)
            continue
        else:
            ymd = current.strftime("%Y%m%d")
            ym = current.strftime("%Y-%m")
            url = f"https://www.casablanca-bourse.com/sites/default/files/bulletins/{ym}/fr/BCFR_{ymd}.pdf"
            download_file(url, key, session, client)

        time.sleep(0.5)

        current += timedelta(days=1)


def main():
    setup_logging("scrape_cse")
    client = get_client()
    session = requests.Session()

    start_date = date.today().replace(day=20) - relativedelta(
        months=1
    )  # date(2016, 8, 1)

    scrape_daily(start_date=start_date, client=client, session=session)


if __name__ == "__main__":
    main()
