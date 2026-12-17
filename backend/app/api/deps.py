from functools import lru_cache

from sqlalchemy import Engine

from app.db.session import get_engine


@lru_cache
def get_db_engine() -> Engine:
    return get_engine()
