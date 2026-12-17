import os

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine

from app.constants import ROOT_PATH

load_dotenv(ROOT_PATH / ".env")

DATABASE_URL_ENV_VAR = "DATABASE_URL"


def get_database_url() -> str:
    url = os.environ.get(DATABASE_URL_ENV_VAR)
    if not url:
        raise RuntimeError(
            f"{DATABASE_URL_ENV_VAR} not set. Add it to .env (see .env.example)."
        )
    return url


def get_engine(url: str | None = None) -> Engine:
    return create_engine(url or get_database_url())
