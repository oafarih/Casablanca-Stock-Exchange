from pathlib import Path

import pytest
from moto import mock_aws

import src.extract.extract_daily as extract_daily_module
import src.extract.extract_financials as extract_financials_module
import src.scrape.scrape_boursenews as scrape_boursenews_module
import src.scrape.scrape_leboursier as scrape_leboursier_module
import src.scrape.scrape_tv as scrape_tv_module
import src.storage.client as client_module
import src.storage.warehouse as warehouse_module
import src.transform.process_daily as process_daily_module
import src.transform.process_financials as process_financials_module
from src.constants import BUCKET_EXTRACTED, BUCKET_READY, BUCKET_SCRAPED

WAREHOUSE_PATH_MODULES = (
    warehouse_module,
    scrape_boursenews_module,
    scrape_leboursier_module,
    extract_financials_module,
    process_daily_module,
    process_financials_module,
)

ROOT_PATH_MODULES = (
    scrape_tv_module,
    extract_daily_module,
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
    for module in WAREHOUSE_PATH_MODULES:
        monkeypatch.setattr(module, "WAREHOUSE_PATH", tmp_path)
    for module in ROOT_PATH_MODULES:
        monkeypatch.setattr(module, "ROOT_PATH", tmp_path)
    return tmp_path


@pytest.fixture
def fixtures_dir():
    return Path(__file__).parent / "fixtures"
