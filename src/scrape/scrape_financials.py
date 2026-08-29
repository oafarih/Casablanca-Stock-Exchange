import io
import json
import logging
import time

import pandas as pd
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

from src.constants import BUCKET_READY, BUCKET_SCRAPED, WEBSOCKET_INTERCEPT
from src.logging_config import setup_logging
from src.storage.client import get_client

TV_FINANCIALS_KEY = lambda symbol: f"tv_financials/{symbol.split('-')[-1]}.json"

logger = logging.getLogger(__name__)


def get_symbols(client) -> list[str]:
    info_bytes = client.get_object(Bucket=BUCKET_READY, Key="info.csv")["Body"].read()
    df_info = pd.read_csv(io.BytesIO(info_bytes))
    df_info = df_info.loc[df_info["Type"] == "stocks"]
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
        {
            "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        },
    )
    return driver


def get_financials(client, driver, symbol: str) -> list:
    key = TV_FINANCIALS_KEY(symbol)

    url = f"https://www.tradingview.com/symbols/{symbol}"
    logger.info(f"-> Loading: {url}")

    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {"source": WEBSOCKET_INTERCEPT},
    )

    driver.get(url)
    logger.debug("Waiting 20s for WebSocket data...")
    time.sleep(20)

    messages = driver.execute_script("return window.__wsMessages || [];")

    body = json.dumps(
        {"financial_data": messages}, indent=2, ensure_ascii=False
    ).encode("utf-8")
    client.put_object(
        Bucket=BUCKET_SCRAPED, Key=key, Body=body, ContentType="application/json"
    )
    logger.info(f"Uploaded -> {BUCKET_SCRAPED}/{key}")
    return messages


def main():
    setup_logging("scrape_financials")
    client = get_client()
    symbols = get_symbols(client)

    driver = None
    for attempt in range(3):
        try:
            driver = setup_driver()
            break
        except WebDriverException:
            logger.exception(f"ERROR launching Chrome, attempt {attempt + 1}/3")
            time.sleep(3)
    if driver is None:
        logger.error("Could not launch Chrome after 3 attempts, giving up.")
        return

    try:
        for symbol in symbols:
            logger.info(f"Symbol: {symbol}")

            messages = get_financials(client, driver, symbol)
            if not messages:
                logger.warning("No financials captured")
            time.sleep(3)
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
