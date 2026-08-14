import time
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

import requests
import urllib3

from src.constants import Path, DATA_PATH, DELAY_CSE, HEADERS_CSE

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def download_file(url: str, filepath: Path, session: requests.Session) -> bool:
    try:
        resp = session.get(url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False)
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.content.strip().startswith(b"{"):
            print(f"Doesn't exist: {filepath.name}")
            return False
        resp.raise_for_status()

        with filepath.open("wb") as f:
            f.write(resp.content)

        size_kb = filepath.stat().st_size / 1024
        print(f"{filepath.name}  ({size_kb:.0f} KB)")
        return True

    except requests.HTTPError as e:
        print(f"HTTP error for {filepath.name}: {e}")
        return False
    except Exception as e:
        print(f"Failed {filepath.name}: {e}")
        return False

def daily_urls(d: date) -> list:
    """All known URL patterns to try for a given date."""
    datestr = d.strftime('%Y%m%d')
    year_month = d.strftime('%Y-%m')
    return [
        f"https://www.casablanca-bourse.com/sites/default/files/"
        f"bulletins/{year_month}/fr/BCFR_{datestr}.pdf",

        #f"https://media.casablanca-bourse.com/sites/default/files/"
        #f"es-auto-upload/fr/BCFR_{datestr}.pdf",

        #f"https://media.casablanca-bourse.com/sites/default/files/"
        #f"BourseWeb/Edition_rapport_BI/Bulletin/FR/BCFR_{datestr}.pdf",

        #f"https://media.casablanca-bourse.com/sites/default/files/"
        #f"{year_month}/bcfr_{datestr}.pdf",
    ]

def monthly_urls(report_month: date, publish_month: date) -> list:
    """All known URL patterns to try for a given report/publish month combo."""
    m = report_month.month
    y = report_month.year
    pub = publish_month.strftime('%Y-%m')
    return [
        f"https://www.casablanca-bourse.com/sites/default/files/"
        f"editionstatistique/{pub}/rapport-mensuel_{m}_{y}.pdf"

        #f"https://media.casablanca-bourse.com/sites/default/files/"
        #f"{pub}/rapport_mensuel_{m}_{y}.pdf",

        #f"https://media.casablanca-bourse.com/sites/default/files/"
        #f"{pub}/rapport_mensuel_{m:02d}_{y}.pdf",

        #f"https://media.casablanca-bourse.com/sites/default/files/"
        #f"BourseWeb/Edition_rapport_BI/statistiques/Mensuel/"
        #f"Rapport%20Mensuel_{m}_{y}.pdf",
    ]

def scrape_daily(start_date: date, download_path: Path, session: requests.Session) -> None:
    today = date.today()
    current = start_date
    download_path.mkdir(parents=True, exist_ok=True)

    print(f"Scraping daily reports from {start_date} to {today}...")

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        filename = f"{current.strftime('%Y-%m-%d')}_daily_report.pdf"
        filepath = download_path / filename

        if filepath.exists():
            print(f"Already exists: {filename}")
            current += timedelta(days=1)
            continue

        for url in daily_urls(current):
            if download_file(url, filepath, session):
                break
            time.sleep(DELAY_CSE)

        current += timedelta(days=1)

def scrape_monthly(start_month: date, download_path: Path, session: requests.Session):
    today = date.today()
    latest_report_month = (today.replace(day=1) - relativedelta(months=1))
    current = start_month.replace(day=1)
    download_path.mkdir(parents=True, exist_ok=True)

    print(f"Scraping monthly reports from {start_month.strftime('%Y-%m')} to {latest_report_month.strftime('%Y-%m')}...")

    while current <= latest_report_month:
        filename = f"{current.strftime('%Y-%m')}_monthly_report.pdf"
        filepath = download_path / filename

        if filepath.exists():
            print(f"Already exists: {filename}")
            current += relativedelta(months=1)
            continue

        found = False
        for months_ahead in range(1, 13):
            publish_month = current + relativedelta(months=months_ahead)

            if publish_month > today:
                break

            for url in monthly_urls(current, publish_month):
                if download_file(url, filepath, session):
                    found = True
                    break
                time.sleep(DELAY_CSE)

            if found:
                break

        current += relativedelta(months=1)

def main(timeframe: str):
    data_path = DATA_PATH / "raw"
    session = requests.Session()

    if timeframe == "daily":
        start_date = date.today().replace(day=20) - relativedelta(months=1) # date(2016, 8, 1)
        download_path = data_path / timeframe
        
        scrape_daily(
            start_date=start_date,
            download_path=download_path,
            session=session
        )
    elif timeframe == "monthly":
        start_month = date.today().replace(day=1) - relativedelta(months=1) # date(2020, 1, 1)
        download_path = data_path / timeframe
        
        scrape_monthly(
            start_month=start_month,
            download_path=download_path,
            session=session
        )
    else:
        print("timeframe must be: 'daily' or 'monthly'")

if __name__ == "__main__":
    main(timeframe="daily")
    main(timeframe="monthly")
