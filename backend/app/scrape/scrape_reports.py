import time
from datetime import date, timedelta
from pathlib import Path

import requests
import urllib3
from dateutil.relativedelta import relativedelta

from app.constants import HEADERS_CSE, RAW_PATH, REPORTS_DIR
from app.log import logged

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

REPORT_FILE = lambda date_str: f"{date_str}_daily_report.pdf"
PARTIAL_SUFFIX = ".tmp"


@logged(suppress=True)
def download_file(url: str, path: Path, session: requests.Session) -> bool:
    resp = session.get(url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False)
    content_type = resp.headers.get("Content-Type", "")
    if "application/json" in content_type or resp.content.strip().startswith(b"{"):
        return False
    resp.raise_for_status()

    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + PARTIAL_SUFFIX)
    partial.write_bytes(resp.content)
    partial.replace(path)
    return True


@logged
def scrape_daily(start_date: date, reports_path: Path, session: requests.Session) -> int:
    today = date.today()
    current = start_date
    downloaded = 0

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        path = reports_path / REPORT_FILE(current.strftime("%Y-%m-%d"))

        if path.exists():
            current += timedelta(days=1)
            continue

        ymd = current.strftime("%Y%m%d")
        ym = current.strftime("%Y-%m")
        url = f"https://www.casablanca-bourse.com/sites/default/files/bulletins/{ym}/fr/BCFR_{ymd}.pdf"
        if download_file(url, path, session):
            downloaded += 1

        time.sleep(0.5)

        current += timedelta(days=1)

    return downloaded


@logged
def main() -> int:
    session = requests.Session()

    start_date = date.today().replace(day=20) - relativedelta(months=1)

    return scrape_daily(start_date=start_date, reports_path=RAW_PATH / REPORTS_DIR, session=session)


if __name__ == "__main__":
    main()
