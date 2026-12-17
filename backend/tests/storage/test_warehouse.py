import duckdb

from app.storage.warehouse import (
    pull_warehouse,
    push_warehouse,
)


def _write_local_duckdb(path, value):
    con = duckdb.connect(str(path))
    con.execute("CREATE OR REPLACE TABLE t (value INTEGER)")
    con.execute("INSERT INTO t VALUES (?)", [value])
    con.close()


def _read_local_duckdb(path):
    con = duckdb.connect(str(path), read_only=True)
    row = con.execute("SELECT value FROM t").fetchone()
    con.close()
    return row[0]


def test_push_then_pull_round_trip(s3_client, warehouse_path):
    local_path = warehouse_path / "sample.duckdb"
    _write_local_duckdb(local_path, 42)

    push_warehouse(s3_client, "sample", "cse-ready")
    assert s3_client.head_object(Bucket="cse-ready", Key="sample.duckdb")

    local_path.unlink()
    pull_warehouse(s3_client, "sample", "cse-ready")
    assert local_path.exists()
    assert _read_local_duckdb(local_path) == 42


def test_push_warehouse_noop_when_no_local_file(s3_client, warehouse_path):
    push_warehouse(s3_client, "missing", "cse-ready")
    listing = s3_client.list_objects_v2(Bucket="cse-ready")
    assert listing.get("KeyCount", 0) == 0


def test_pull_warehouse_noop_when_bucket_empty(s3_client, warehouse_path):
    pull_warehouse(s3_client, "missing", "cse-ready")
    assert not (warehouse_path / "missing.duckdb").exists()


def test_pull_warehouse_skips_download_when_local_copy_exists(
        s3_client, warehouse_path
    ):
    local_path = warehouse_path / "sample.duckdb"
    _write_local_duckdb(local_path, 1)
    push_warehouse(s3_client, "sample", "cse-ready")

    _write_local_duckdb(local_path, 2)
    pull_warehouse(s3_client, "sample", "cse-ready")

    assert _read_local_duckdb(local_path) == 2


def test_push_pull_with_key_override(s3_client, warehouse_path):
    local_path = warehouse_path / "news.duckdb"
    _write_local_duckdb(local_path, 7)

    push_warehouse(s3_client, "news", "cse-scraped", key="news/boursenews.duckdb")
    assert s3_client.head_object(Bucket="cse-scraped", Key="news/boursenews.duckdb")

    local_path.unlink()
    pull_warehouse(s3_client, "news", "cse-scraped", key="news/boursenews.duckdb")
    assert _read_local_duckdb(local_path) == 7
