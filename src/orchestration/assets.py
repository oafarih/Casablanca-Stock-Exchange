from dagster import asset

from src.extract.extract_daily import main as extract_daily_main
from src.extract.extract_financials import main as extract_financials_main
from src.scrape.scrape_boursenews import main as scrape_boursenews_main
from src.scrape.scrape_cse import main as scrape_cse_main
from src.scrape.scrape_financials import main as scrape_financials_main
from src.scrape.scrape_leboursier import main as scrape_leboursier_main
from src.scrape.scrape_tv import main as scrape_tv_main
from src.transform.process_daily import main as process_daily_main
from src.transform.process_financials import main as process_financials_main


@asset
def scrape_cse() -> None:
    scrape_cse_main()


@asset
def scrape_tv() -> None:
    scrape_tv_main()


@asset
def scrape_boursenews() -> None:
    scrape_boursenews_main()


@asset
def scrape_leboursier() -> None:
    scrape_leboursier_main()


@asset
def scrape_financials() -> None:
    scrape_financials_main()


@asset(deps=[scrape_cse])
def extract_daily() -> None:
    extract_daily_main()


@asset(deps=[scrape_financials])
def extract_financials() -> None:
    extract_financials_main()


@asset(deps=[extract_daily])
def process_daily() -> None:
    process_daily_main()


@asset(deps=[process_daily, extract_financials])
def process_financials() -> None:
    process_financials_main()
