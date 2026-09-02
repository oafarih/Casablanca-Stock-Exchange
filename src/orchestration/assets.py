from dagster import asset

from src.extract.extract_financials import main as extract_financials_main
from src.extract.extract_reports import main as extract_reports_main
from src.scrape.scrape_boursenews import main as scrape_boursenews_main
from src.scrape.scrape_financials import main as scrape_financials_main
from src.scrape.scrape_holidays import main as scrape_holidays_main
from src.scrape.scrape_leboursier import main as scrape_leboursier_main
from src.scrape.scrape_live_market import main as scrape_live_market_main
from src.scrape.scrape_ohlcv import main as scrape_ohlcv_main
from src.scrape.scrape_reports import main as scrape_reports_main
from src.transform.process_fundamental import main as process_fundamental_main
from src.transform.process_market import main as process_market_main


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
def scrape_leboursier() -> None:
    scrape_leboursier_main()


@asset
def scrape_financials() -> None:
    scrape_financials_main()


@asset
def scrape_holidays() -> None:
    scrape_holidays_main()


@asset
def scrape_live_market() -> None:
    scrape_live_market_main()


@asset(deps=[scrape_reports])
def extract_reports() -> None:
    extract_reports_main()


@asset(deps=[scrape_financials])
def extract_financials() -> None:
    extract_financials_main()


@asset(deps=[extract_reports])
def process_market() -> None:
    process_market_main()


@asset(deps=[process_market, extract_financials])
def process_fundamental() -> None:
    process_fundamental_main()
