import time
from datetime import date, timedelta

import requests
import urllib3
from dateutil.relativedelta import relativedelta

from app.constants import BUCKET_SCRAPED, HEADERS_CSE
from app.log import logged
from app.storage.client import get_client, object_exists

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

REPORT_KEY = lambda date_str: f"reports/{date_str}_daily_report.pdf"


@logged(suppress=True)
def download_file(url: str, key: str, session: requests.Session, client) -> bool:
    resp = session.get(url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False)
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type or resp.content.strip().startswith(b"{"):
        return False
    resp.raise_for_status()

    client.put_object(
        Bucket=BUCKET_SCRAPED,
        Key=key,
        Body=resp.content,
        ContentType="application/pdf",
    )
    return True


@logged
def scrape_daily(start_date: date, client, session: requests.Session) -> None:
    today = date.today()
    current = start_date

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        date_str = current.strftime("%Y-%m-%d")
        key = REPORT_KEY(date_str)

        if object_exists(client, BUCKET_SCRAPED, key):
            current += timedelta(days=1)
            continue
        else:
            ymd = current.strftime("%Y%m%d")
            ym = current.strftime("%Y-%m")
            url = f"https://www.casablanca-bourse.com/sites/default/files/bulletins/{ym}/fr/BCFR_{ymd}.pdf"
            download_file(url, key, session, client)

        time.sleep(0.5)

        current += timedelta(days=1)


@logged
def main():
    client = get_client()
    session = requests.Session()

    start_date = date.today().replace(day=20) - relativedelta(months=1)

    scrape_daily(start_date=start_date, client=client, session=session)


if __name__ == "__main__":
    main()
