import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from loguru import logger
from moto import mock_aws
from sqlalchemy import create_engine

import app.db.import_duckdb as import_duckdb_module
import app.storage.client as client_module
import app.storage.warehouse as warehouse_module
from app.constants import BUCKET_EXTRACTED, BUCKET_READY, BUCKET_SCRAPED

TEST_DATABASE_URL_ENV_VAR = "TEST_DATABASE_URL"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

ROOT_PATH_MODULES = (
    warehouse_module,
    import_duckdb_module,
)


@pytest.fixture(autouse=True, scope="session")
def silence_log_sinks():
    logger.remove()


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


def alembic_config(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture
def pg_url():
    url = os.environ.get(TEST_DATABASE_URL_ENV_VAR)
    if not url:
        pytest.skip(f"{TEST_DATABASE_URL_ENV_VAR} not set")
    return url


@pytest.fixture
def pg_engine(pg_url):
    config = alembic_config(pg_url)
    command.upgrade(config, "head")
    engine = create_engine(pg_url)
    yield engine
    engine.dispose()
    command.downgrade(config, "base")
