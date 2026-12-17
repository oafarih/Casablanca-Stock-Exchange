from dagster import asset

from app.extract.extract_reports import main as extract_reports_main
from app.scrape.scrape_boursenews import main as scrape_boursenews_main
from app.scrape.scrape_holidays import main as scrape_holidays_main
from app.scrape.scrape_live_market import main as scrape_live_market_main
from app.scrape.scrape_ohlcv import main as scrape_ohlcv_main
from app.scrape.scrape_reports import main as scrape_reports_main
from app.transform.process_market import main as process_market_main


@asset
def scrape_reports() -> None:
    scrape_reports_main()


@asset
def scrape_ohlcv() -> None:
    scrape_ohlcv_main()


@asset
def scrape_boursenews() -> None:
    scrape_boursenews_main()


@asset
def scrape_holidays() -> None:
    scrape_holidays_main()


@asset
def scrape_live_market() -> None:
    scrape_live_market_main()


@asset(deps=[scrape_reports])
def extract_reports() -> None:
    extract_reports_main()


@asset(deps=[extract_reports])
def process_market() -> None:
    process_market_main()
