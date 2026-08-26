import time
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

import requests
import urllib3

from src.constants import BUCKET_SCRAPED, HEADERS_CSE
from src.storage.client import get_client, object_exists

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def download_file(url: str, key: str, session: requests.Session, client) -> bool:
    try:
        resp = session.get(url, headers=HEADERS_CSE, verify=False, timeout=10, stream=False)
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.content.strip().startswith(b"{"):
            print(f"Doesn't exist: {key}")
            return False
        resp.raise_for_status()

        client.put_object(
            Bucket=BUCKET_SCRAPED,
            Key=key,
            Body=resp.content,
            ContentType="application/pdf",
        )

        size_kb = len(resp.content) / 1024
        print(f"{key}  ({size_kb:.0f} KB)")

    except requests.HTTPError as e:
        print(f"HTTP error for {key}: {e}")
    
    except Exception as e:
        print(f"Failed {key}: {e}")

def scrape_daily(start_date: date, client, session: requests.Session) -> None:
    today = date.today()
    current = start_date

    print(f"Scraping daily reports from {start_date} to {today}...")

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        date_str = current.strftime('%Y-%m-%d')
        key = f"daily_bulletins/{date_str}_daily_report.pdf"

        if object_exists(client, BUCKET_SCRAPED, key):
            print(f"Already exists: {key}")
            current += timedelta(days=1)
            continue
        else:
            ymd = current.strftime('%Y%m%d')
            ym = current.strftime('%Y-%m')
            url = f"https://www.casablanca-bourse.com/sites/default/files/bulletins/{ym}/fr/BCFR_{ymd}.pdf"
            download_file(url, key, session, client)

        time.sleep(0.5)

        current += timedelta(days=1)

def scrape_monthly(start_date: date, client, session: requests.Session):
    today = date.today()
    latest_report_month = (today.replace(day=1) - relativedelta(months=1))
    current = start_date.replace(day=1)

    print(f"Scraping monthly reports from {start_date.strftime('%Y-%m')} to {latest_report_month.strftime('%Y-%m')}...")

    while current <= latest_report_month:
        month_str = current.strftime('%Y-%m')
        key = f"monthly/{month_str}_monthly_report.pdf"

        if object_exists(client, BUCKET_SCRAPED, key):
            print(f"Already exists: {key}")
            current += relativedelta(months=1)
            continue
        else:
            m = current.month
            y = current.year
            pub = (current + relativedelta(months=1)).strftime('%Y-%m')
            url = f"https://www.casablanca-bourse.com/sites/default/files/editionstatistique/{pub}/rapport-mensuel_{m}_{y}.pdf"
            download_file(url, key, session, client)
        
        time.sleep(0.5)

        current += relativedelta(months=1)

def main(timeframe: str):
    client = get_client()
    session = requests.Session()

    if timeframe == "daily":
        start_date = date.today().replace(day=20) - relativedelta(months=1) # date(2016, 8, 1)

        scrape_daily(
            start_date=start_date,
            client=client,
            session=session
        )
    elif timeframe == "monthly":
        start_date = date.today().replace(day=1) - relativedelta(months=1) # date(2020, 1, 1)

        scrape_monthly(
            start_date=start_date,
            client=client,
            session=session
        )
    else:
        print("timeframe must be: 'daily' or 'monthly'")

if __name__ == "__main__":
    main(timeframe="daily")
    #main(timeframe="monthly")
