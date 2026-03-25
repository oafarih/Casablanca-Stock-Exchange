import os
import requests
import urllib3
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
import time

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ─── CONFIG ────────────────────────────────────────────────────────────────────
DOWNLOAD_DIRS = {
    "daily_stats":   "daily_statistics/data/raw",
    "monthly_stats": "monthly_statistics/data/raw",
}

# Historical start points
DAILY_HISTORY_START   = date(2023, 1, 1)   # adjust as needed
MONTHLY_HISTORY_START = date(2023, 1, 1)   # adjust as needed

DELAY = 0.3  # seconds between requests (be polite)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
# ───────────────────────────────────────────────────────────────────────────────

def download_file(url: str, filepath: str, session: requests.Session) -> bool:
    if os.path.exists(filepath):
        print(f"  ⏭  Already exists: {os.path.basename(filepath)}")
        return True
    try:
        resp = session.get(url, headers=HEADERS, verify=False, timeout=30, stream=False)
        
        # Server returns JSON error body when file doesn't exist
        content_type = resp.headers.get("Content-Type", "")
        if "application/json" in content_type or resp.content.strip().startswith(b"{"):
            return False  # file doesn't exist for this date

        resp.raise_for_status()

        with open(filepath, "wb") as f:
            f.write(resp.content)

        size_kb = os.path.getsize(filepath) / 1024
        print(f"  ✓  {os.path.basename(filepath)}  ({size_kb:.0f} KB)")
        return True

    except requests.HTTPError as e:
        print(f"  ✗  HTTP error for {os.path.basename(filepath)}: {e}")
        return False
    except Exception as e:
        print(f"  ✗  Failed {os.path.basename(filepath)}: {e}")
        return False


def daily_urls(d: date) -> list:
    """Returns all known URL patterns to try for a given date."""
    datestr = d.strftime('%Y%m%d')
    return [
        # Pattern 1 — standard (most reports)
        f"https://media.casablanca-bourse.com/sites/default/files/"
        f"es-auto-upload/fr/BCFR_{datestr}.pdf",

        # Pattern 2 — legacy path
        f"https://media.casablanca-bourse.com/sites/default/files/"
        f"BourseWeb/Edition_rapport_BI/Bulletin/FR/BCFR_{datestr}.pdf",
    ]


def scrape_daily(historical: bool, session: requests.Session):
    download_dir = DOWNLOAD_DIRS["daily_stats"]
    os.makedirs(download_dir, exist_ok=True)

    today      = date.today()
    start_date = DAILY_HISTORY_START if historical else today

    total_found, total_missing = 0, 0
    current = start_date

    print(f"\n  Scraping daily reports from {start_date} to {today}...\n")

    while current <= today:
        if current.weekday() >= 5:
            current += timedelta(days=1)
            continue

        filename = f"{current.strftime('%Y-%m-%d')}_daily_report.pdf"
        filepath = os.path.join(download_dir, filename)

        if os.path.exists(filepath):
            print(f"  ⏭  Already exists: {filename}")
            total_found += 1
            current += timedelta(days=1)
            continue

        found = False
        for url in daily_urls(current):
            if download_file(url, filepath, session):
                found = True
                total_found += 1
                break
            time.sleep(DELAY)

        if not found:
            total_missing += 1  # holiday or no session — skip silently

        current += timedelta(days=1)

    return total_found, total_missing


def monthly_urls(report_month: date, publish_month: date) -> list:
    """
    Returns all known URL patterns to try for a given report/publish month combo.
    """
    m = report_month.month
    y = report_month.year
    pub = publish_month.strftime('%Y-%m')

    return [
        # Pattern 1 — standard (most reports)
        f"https://media.casablanca-bourse.com/sites/default/files/"
        f"{pub}/rapport_mensuel_{m}_{y}.pdf",

        # Pattern 2 — zero-padded month (e.g. Jan/Feb 2025)
        f"https://media.casablanca-bourse.com/sites/default/files/"
        f"{pub}/rapport_mensuel_{m:02d}_{y}.pdf",

        # Pattern 3 — legacy path, no publish month folder (e.g. Jan 2023)
        f"https://media.casablanca-bourse.com/sites/default/files/"
        f"BourseWeb/Edition_rapport_BI/statistiques/Mensuel/"
        f"Rapport%20Mensuel_{m}_{y}.pdf",
    ]


def scrape_monthly(historical: bool, session: requests.Session):
    download_dir = DOWNLOAD_DIRS["monthly_stats"]
    os.makedirs(download_dir, exist_ok=True)

    today = date.today()
    latest_report_month = (today.replace(day=1) - relativedelta(months=1))
    start_month = MONTHLY_HISTORY_START.replace(day=1) if historical else latest_report_month

    total_found, total_missing = 0, 0
    current = start_month

    print(f"\n  Scraping monthly reports from {start_month.strftime('%Y-%m')} "
          f"to {latest_report_month.strftime('%Y-%m')}...\n")

    while current <= latest_report_month:
        filename = f"{current.strftime('%Y-%m')}_monthly_report.pdf"
        filepath = os.path.join(download_dir, filename)

        if os.path.exists(filepath):
            print(f"  ⏭  Already exists: {filename}")
            total_found += 1
            current += relativedelta(months=1)
            continue

        found = False

        # Outer loop: try each publish month (report_month+1 up to +12)
        for months_ahead in range(1, 13):
            publish_month = current + relativedelta(months=months_ahead)

            if publish_month > today:
                break

            # Inner loop: try all URL patterns for this publish month
            for url in monthly_urls(current, publish_month):
                print(f"  ⟳  {current.strftime('%Y-%m')} trying {url.split('files/')[-1]}...")
                if download_file(url, filepath, session):
                    found = True
                    break
                time.sleep(DELAY)

            if found:
                total_found += 1
                break

        # If still not found, try legacy pattern once (no publish month in path)
        if not found:
            legacy_url = (
                f"https://media.casablanca-bourse.com/sites/default/files/"
                f"BourseWeb/Edition_rapport_BI/statistiques/Mensuel/"
                f"Rapport%20Mensuel_{current.month}_{current.year}.pdf"
            )
            print(f"  ⟳  {current.strftime('%Y-%m')} trying legacy path...")
            if download_file(legacy_url, filepath, session):
                found = True
                total_found += 1

        if not found:
            print(f"  –  {current.strftime('%Y-%m')}: not found in any pattern or publish month")
            total_missing += 1

        current += relativedelta(months=1)

    return total_found, total_missing


def scrape(filter_key: str = "daily_stats", historical: bool = True):
    """
    Args:
        filter_key : "daily_stats"   → Bulletin de la cote (BCFR PDFs)
                     "monthly_stats" → Rapport des statistiques mensuelles
        historical : True  → download everything from the history start date
                     False → download only the latest file
    """
    if filter_key not in DOWNLOAD_DIRS:
        raise ValueError(f"Unknown filter_key '{filter_key}'. Choose from: {list(DOWNLOAD_DIRS)}")

    mode_label = "HISTORICAL" if historical else "LATEST ONLY"

    print("=" * 60)
    print(f"  Bourse de Casablanca — Direct URL Scraper")
    print(f"  Filter : {filter_key}")
    print(f"  Mode   : {mode_label}")
    print("=" * 60)

    session = requests.Session()

    if filter_key == "daily_stats":
        found, missing = scrape_daily(historical, session)
    else:
        found, missing = scrape_monthly(historical, session)

    print(f"\n{'=' * 60}")
    print(f"  Done!  {found} downloaded,  {missing} not found (holidays/gaps)")
    print(f"  Saved to: {os.path.abspath(DOWNLOAD_DIRS[filter_key])}")
    print(f"{'=' * 60}")


# ─── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    scrape(
        filter_key = "daily_stats",   # "daily_stats" | "monthly_stats"
        historical = True,            # True = full history | False = latest only
    )