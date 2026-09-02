from pathlib import Path

import pytest
from moto import mock_aws

import src.extract.extract_financials as extract_financials_module
import src.extract.extract_reports as extract_reports_module
import src.orchestration.schedule_utils as schedule_utils_module
import src.scrape.scrape_boursenews as scrape_boursenews_module
import src.scrape.scrape_holidays as scrape_holidays_module
import src.scrape.scrape_leboursier as scrape_leboursier_module
import src.scrape.scrape_live_market as scrape_live_market_module
import src.scrape.scrape_ohlcv as scrape_ohlcv_module
import src.storage.client as client_module
import src.storage.warehouse as warehouse_module
import src.transform.process_fundamental as process_fundamental_module
import src.transform.process_market as process_market_module
from src.constants import BUCKET_EXTRACTED, BUCKET_READY, BUCKET_SCRAPED

ROOT_PATH_MODULES = (
    warehouse_module,
    schedule_utils_module,
    scrape_boursenews_module,
    scrape_holidays_module,
    scrape_leboursier_module,
    scrape_live_market_module,
    scrape_ohlcv_module,
    extract_reports_module,
    extract_financials_module,
    process_market_module,
    process_fundamental_module,
)


@pytest.fixture(autouse=True)
def aws_credentials(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SECURITY_TOKEN", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("BUCKETS_ROOT_USER", "testing")
    monkeypatch.setenv("BUCKETS_ROOT_PASSWORD", "testing")
    monkeypatch.setattr(client_module, "BUCKETS_ENDPOINT", None)


@pytest.fixture
def s3_client():
    with mock_aws():
        client = client_module.get_client()
        for bucket in (BUCKET_SCRAPED, BUCKET_EXTRACTED, BUCKET_READY):
            client.create_bucket(Bucket=bucket)
        yield client


@pytest.fixture(autouse=True)
def warehouse_path(tmp_path, monkeypatch):
    for module in ROOT_PATH_MODULES:
        monkeypatch.setattr(module, "ROOT_PATH", tmp_path)
    resolved = tmp_path / "data" / "warehouse"
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


@pytest.fixture
def fixtures_dir():
    return Path(__file__).parent / "fixtures"
