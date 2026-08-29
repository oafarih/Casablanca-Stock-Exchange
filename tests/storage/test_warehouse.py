import duckdb

from src.storage.warehouse import (
    already_ingested,
    ensure_ingested_table,
    mark_ingested,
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


def test_ensure_ingested_table_is_idempotent():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_test", {"report_date": "DATE"})
    ensure_ingested_table(con, "_ingested_test", {"report_date": "DATE"})
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert "_ingested_test" in tables
    con.close()


def test_ensure_ingested_table_without_extra_cols():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_plain")
    mark_ingested(con, "_ingested_plain", "key-1")
    assert already_ingested(con, "_ingested_plain", "key-1") is True
    con.close()


def test_mark_ingested_and_already_ingested_round_trip():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_test", {"report_date": "DATE"})
    assert already_ingested(con, "_ingested_test", "key-1") is False
    mark_ingested(con, "_ingested_test", "key-1", report_date="2025-01-01")
    assert already_ingested(con, "_ingested_test", "key-1") is True
    con.close()


def test_mark_ingested_ignores_duplicate_source_key():
    con = duckdb.connect(":memory:")
    ensure_ingested_table(con, "_ingested_test")
    mark_ingested(con, "_ingested_test", "key-1")
    mark_ingested(con, "_ingested_test", "key-1")
    count = con.execute(
        "SELECT COUNT(*) FROM _ingested_test WHERE source_key = 'key-1'"
    ).fetchone()[0]
    assert count == 1
    con.close()
