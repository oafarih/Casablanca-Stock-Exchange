import json
import time

import pandas as pd
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from src.constants import DATA_PATH, WEBSOCKET_INTERCEPT

def get_symbols() -> list[str]:
    info_path = DATA_PATH / "ohlcv" / "info.csv"
    df_info = pd.read_csv(info_path)
    df_info = df_info.loc[df_info["Type"] == "Stock"]
    df_info["Exchange-Symbol"] = df_info["Exchange"] + "-" + df_info["Symbol"]
    return df_info["Exchange-Symbol"].to_list()

def setup_driver():
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()), options=options
    )
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"},
    )
    return driver

def get_financials(driver, symbol: str) -> list:
    asset_dir = DATA_PATH / "raw" / "financials"
    asset_dir.mkdir(parents=True, exist_ok=True)
    raw_path = asset_dir / f"{symbol.split("-")[-1]}.json"

    if raw_path.exists():
        print(f"File already exists: {raw_path}")
        with open(raw_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            messages = data.get("financial_data", [])
        return messages

    url = (
        f"https://www.tradingview.com/symbols/"
        f"{symbol}/financials-income-statement/"
    )
    print(f"-> Loading: {url}")

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": WEBSOCKET_INTERCEPT},
    )

    driver.get(url)
    print("Waiting 20s for WebSocket data...")
    time.sleep(20)

    messages = driver.execute_script("return window.__wsMessages || [];")

    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump({"financial_data": messages}, f, indent=2, ensure_ascii=False)
    print(f"Full Scrape dump -> {raw_path}")
    return messages

def main():
    symbols = get_symbols()
    driver = setup_driver()

    try:
        for symbol in symbols:
            print(f"\n{'═' * 50}")
            print(f"Symbol: {symbol}")
            print(f"{'═' * 50}")

            messages = get_financials(driver, symbol)
            if not messages:
                print("No financials captured")
            time.sleep(3)
    finally:
        driver.quit()

if __name__ == "__main__":
    main()
