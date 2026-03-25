import os
import time
import requests
import urllib3
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import StaleElementReferenceException
from webdriver_manager.chrome import ChromeDriverManager
from datetime import datetime

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

PAGE_URL = "https://www.casablanca-bourse.com/fr/editions-statistiques"
DELAY = 2.0
DEBUG = False
FILTERS = {
    "daily_stats": "Bulletin de la cote",
    "monthly_stats": "Rapport des statistiques mensuelles",
}
DOWNLOAD_DIRS = {
    "daily_stats": "daily_statistics/data/raw",
    "monthly_stats":  "monthly_statistics/data/raw",
}

def sanitize_filename(name):
    return "".join(c for c in name if c not in r'\/:*?"<>|').strip()

def format_date(date_str):
    """Convert dd/mm/yyyy -> yyyy-mm-dd. Returns original string if parsing fails."""
    try:
        return datetime.strptime(date_str, "%d/%m/%Y").strftime("%Y-%m-%d")
    except ValueError:
        return date_str

def already_downloaded(filepath):
    return os.path.exists(filepath)

def download_pdf(url, filename, download_dir, session):
    filepath = os.path.join(download_dir, filename)
    if already_downloaded(filepath):
        print(f"Already exists, skipping: {filename}")
        return
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": PAGE_URL,
    }
    try:
        resp = session.get(url, headers=headers, verify=False, timeout=60, stream=True)
        resp.raise_for_status()
        with open(filepath, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        size_kb = os.path.getsize(filepath) / 1024
        print(f"{filename} ({size_kb:.0f} KB)")
    except Exception as e:
        print(f"Failed {filename}: {e}")

def setup_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=options
    )

def debug_pagination(driver):
    print("\n── DEBUG: Scanning pagination elements ──")
    for sel in ["[class*='pagination']", "[class*='pager']", "[class*='page']", "nav", "ul li a"]:
        els = driver.find_elements(By.CSS_SELECTOR, sel)
        if els:
            print(f"\n  Selector '{sel}' found {len(els)} element(s):")
            for el in els[:10]:
                print(f"    tag={el.tag_name} | text='{el.text.strip()[:40]}' "
                      f"| class='{el.get_attribute('class')}' | href='{el.get_attribute('href')}'")
    print("── END DEBUG ──\n")

def get_first_bulletin_date(driver):
    """Grab the date text of the first bulletin - used to detect page change."""
    try:
        for sp in driver.find_elements(By.CSS_SELECTOR, "span, div, p"):
            txt = sp.text.strip()
            if len(txt) == 10 and txt.count("/") == 2:
                return txt
    except Exception:
        pass
    return None

def wait_for_page_change(driver, old_date, timeout=15):
    start = time.time()
    while time.time() - start < timeout:
        new_date = get_first_bulletin_date(driver)
        if new_date and new_date != old_date:
            return True
        time.sleep(0.5)
    return False

def click_next_page(driver, current_page):
    target = current_page + 1
    print(f"-> Looking for page {target} button...")

    # Strategy 1: element whose visible text is the target page number
    for el in driver.find_elements(By.XPATH, f"//*[normalize-space(text())='{target}']"):
        if el.tag_name in ("a", "button", "li", "span"):
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
                time.sleep(0.3)
                driver.execute_script("arguments[0].click();", el)
                print(f"-> Clicked page {target} (text match)")
                return True
            except Exception as e:
                print(f"Strategy 1 failed: {e}")

    # Strategy 2: aria-label or data-page attribute
    for el in driver.find_elements(
        By.XPATH, f"//*[@aria-label='{target}' or @data-page='{target}']"
    ):
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
            time.sleep(0.3)
            driver.execute_script("arguments[0].click();", el)
            print(f"Clicked page {target} (aria/data attribute)")
            return True
        except Exception as e:
            print(f"Strategy 2 failed: {e}")

    # Strategy 3: next / > / » / suivant button
    for el in driver.find_elements(By.XPATH, "//a | //button"):
        txt   = el.text.strip().lower()
        label = (el.get_attribute("aria-label") or "").lower()
        if txt in [">", "»", "next", "suivant", "->"] or label in [">", "»", "next", "suivant"]:
            try:
                driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
                time.sleep(0.3)
                driver.execute_script("arguments[0].click();", el)
                print(f"Clicked next button (label='{txt or label}')")
                return True
            except Exception as e:
                print(f"Strategy 3 failed: {e}")

    print(f"  No page {target} button found")
    return False

def scrape_page(driver, session, page_num, download_dir, filter_key):
    """Scrape all PDFs from the current page. Returns count of files processed."""
    time.sleep(DELAY)

    file_prefix = {
        "daily_stats": "daily_report",
        "monthly_stats":  "monthly_report",
    }.get(filter_key, filter_key)

    def collect_entries():
        entries, seen_hrefs = [], set()
        all_links = driver.find_elements(By.CSS_SELECTOR, "a[href]")

        i = 0
        while i < len(all_links):
            try:
                link = all_links[i]
                href = link.get_attribute("href") or ""
                text = link.text.strip()
            except StaleElementReferenceException:
                print("Stale element detected, re-fetching links...")
                return None

            if href in seen_hrefs or not href:
                i += 1
                continue

            if "télécharger" in text.lower() or "telecharger" in text.lower():
                seen_hrefs.add(href)
                entry = {"télécharger": href, "date": "unknown"}

                try:
                    parent = link.find_element(By.XPATH, "./ancestor::*[3]")
                    for sp in parent.find_elements(By.CSS_SELECTOR, "span, div, p"):
                        txt = sp.text.strip()
                        if len(txt) == 10 and txt.count("/") == 2:
                            entry["date"] = format_date(txt)
                            break
                except StaleElementReferenceException:
                    pass
                except Exception:
                    pass

                entries.append(entry)
            i += 1

        return entries

    entries = None
    for attempt in range(1, 4):
        entries = collect_entries()
        if entries is not None:
            break
        print(f"Retry attempt {attempt}/3...")
        time.sleep(1)

    if entries is None:
        print("Could not collect links after 3 attempts, skipping page.")
        return 0

    print(f"Found {len(entries)} item(s) on this page")
    count = 0

    for idx, entry in enumerate(entries, 1):
        date_str = entry.get("date", "unknown")

        if entry.get("télécharger"):
            filename = sanitize_filename(
                f"{date_str}_{file_prefix}.pdf"
            )
            download_pdf(entry["télécharger"], filename, download_dir, session)
            count += 1

    return count

def scrape(filter_key="daily_stats", historical=True):
    """
    Main scraping entry point.

    Args:
        filter_key  : "daily_stats" | "monthly_stats"
        historical  : True | False
    """
    if filter_key not in FILTERS:
        raise ValueError(f"Unknown filter_key '{filter_key}'. Choose from: {list(FILTERS)}")

    filter_label = FILTERS[filter_key]
    download_dir = DOWNLOAD_DIRS[filter_key]
    os.makedirs(download_dir, exist_ok=True)

    mode_label = "HISTORICAL (all pages)" if historical else "LATEST (page 1 only)"
    print("=" * 100)
    print(f"Bourse de Casablanca Scraper")
    print(f"Filter  : {filter_label}")
    print(f"Mode    : {mode_label}")
    print(f"Output  : {os.path.abspath(download_dir)}")
    print("=" * 100)

    driver  = setup_driver()
    session = requests.Session()
    total   = 0

    try:
        print(f"\n-> Loading page...")
        driver.get(PAGE_URL)
        wait = WebDriverWait(driver, 20)

        print(f"-> Selecting '{filter_label}'...")
        try:
            dropdown = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "select")))
            Select(dropdown).select_by_visible_text(filter_label)
            time.sleep(0.5)
            print("Filter selected")

            appliquer = wait.until(EC.element_to_be_clickable((
                By.XPATH,
                "//button[normalize-space(text())='Appliquer'] | //input[@value='Appliquer']"
            )))
            driver.execute_script("arguments[0].click();", appliquer)
            print("'Appliquer' clicked")
            time.sleep(2)
        except Exception as e:
            print(f"Filter failed ({e}), proceeding...")

        for cookie in driver.get_cookies():
            session.cookies.set(cookie["name"], cookie["value"])

        if DEBUG:
            debug_pagination(driver)

        page_num = 1
        while True:
            print(f"\n{'═'*10}")
            print(f"Page {page_num}")
            print(f"{'═'*10}")

            old_date = get_first_bulletin_date(driver)
            total += scrape_page(driver, session, page_num, download_dir, filter_key)

            if not historical:
                print("\nLatest-only mode - stopping after page 1.")
                break

            if not click_next_page(driver, page_num):
                print("\nNo more pages. Scraping complete!")
                break

            print(f"-> Waiting for page {page_num + 1} to load...")
            if not wait_for_page_change(driver, old_date):
                print("Page content didn't change - likely last page.")
                break

            page_num += 1

        print(f"\n{'='*100}")
        print(f"Done! {total} file(s) downloaded.")
        print(f"Saved to: {os.path.abspath(download_dir)}")
        print(f"{'='*100}")

    finally:
        driver.quit()

if __name__ == "__main__":
    scrape(
        filter_key = "daily_stats",   # "daily_stats" | "monthly_stats"
        historical = True,            # True = all pages | False = latest page only
    )
