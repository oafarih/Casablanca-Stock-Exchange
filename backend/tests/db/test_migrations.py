import pytest
from sqlalchemy import inspect

from app.db.models import Base

pytestmark = pytest.mark.postgres


def test_upgrade_creates_every_model_table(pg_engine):
    tables = set(inspect(pg_engine).get_table_names())
    assert set(Base.metadata.tables) <= tables


def test_upgrade_matches_models_column_for_column(pg_engine):
    inspector = inspect(pg_engine)
    for name, table in Base.metadata.tables.items():
        db_columns = {c["name"] for c in inspector.get_columns(name)}
        assert db_columns == {c.name for c in table.columns}, name
