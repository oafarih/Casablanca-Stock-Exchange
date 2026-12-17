import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_db_engine
from app.api.main import app


@pytest.fixture
def client(pg_engine):
    app.dependency_overrides[get_db_engine] = lambda: pg_engine
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
