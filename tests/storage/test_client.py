import pytest
from moto import mock_aws

import src.storage.client as client_module
from src.storage.client import get_client, object_exists


def test_get_client_raises_without_credentials(monkeypatch):
    monkeypatch.delenv("BUCKETS_ROOT_USER", raising=False)
    monkeypatch.delenv("BUCKETS_ROOT_PASSWORD", raising=False)
    with pytest.raises(RuntimeError):
        get_client()


def test_get_client_raises_with_only_user_set(monkeypatch):
    monkeypatch.setenv("BUCKETS_ROOT_USER", "someone")
    monkeypatch.delenv("BUCKETS_ROOT_PASSWORD", raising=False)
    with pytest.raises(RuntimeError):
        get_client()


def test_get_client_returns_client_with_credentials(monkeypatch):
    monkeypatch.setenv("BUCKETS_ROOT_USER", "testing")
    monkeypatch.setenv("BUCKETS_ROOT_PASSWORD", "testing")
    with mock_aws():
        client = get_client()
        assert client.meta.service_model.service_name == "s3"


def test_get_client_uses_module_level_endpoint(monkeypatch):
    monkeypatch.setattr(
        client_module, "BUCKETS_ENDPOINT", "http://example-endpoint:9000"
    )
    monkeypatch.setenv("BUCKETS_ROOT_USER", "testing")
    monkeypatch.setenv("BUCKETS_ROOT_PASSWORD", "testing")
    with mock_aws():
        client = get_client()
        assert client.meta.endpoint_url == "http://example-endpoint:9000"


def test_object_exists_true_when_present(s3_client):
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="daily_bulletins/2025-01-01_daily_report.pdf",
        Body=b"data",
    )
    assert (
        object_exists(
            s3_client, "cse-scraped", "daily_bulletins/2025-01-01_daily_report.pdf"
        )
        is True
    )


def test_object_exists_false_when_missing(s3_client):
    assert (
        object_exists(s3_client, "cse-scraped", "daily_bulletins/missing.pdf") is False
    )
