import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from loguru import logger
from sqlalchemy import create_engine

TEST_DATABASE_URL_ENV_VAR = "TEST_DATABASE_URL"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture(autouse=True, scope="session")
def silence_log_sinks():
    logger.remove()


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
