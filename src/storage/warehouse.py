"""Sync helpers for local DuckDB warehouse files <-> object storage.

DuckDB is an embedded, single-writer database engine — it can't be opened
directly against an object-storage key the way a client-server database
could. The pattern used here instead: keep one local .duckdb file per
named warehouse (e.g. "daily_bulletins", "stocks", "indices") under
ROOT_PATH/data/warehouse/, and sync the whole file to/from a bucket at the
start/end of a run:

- pull_warehouse(): if no local copy exists yet, download the bucket's
  copy first, so a fresh clone / different machine picks up existing
  history instead of starting from an empty database and re-processing
  everything.
- push_warehouse(): upload the local file, overwriting the bucket's
  previous copy. Bucket versioning (enabled on every bucket via
  docker-compose.yml's silo-init) keeps that previous copy recoverable.

`bucket` defaults to BUCKET_EXTRACTED since that's where this started
(the daily-bulletins extraction warehouse); pass a different bucket
explicitly for warehouses that belong elsewhere, e.g. the OHLCV
stocks/indices warehouses in BUCKET_READY.
"""

from src.constants import ROOT_PATH, BUCKET_EXTRACTED
from src.storage.client import object_exists

WAREHOUSE_PATH = ROOT_PATH / "data" / "warehouse"

def pull_warehouse(client, name, bucket=BUCKET_EXTRACTED) -> None:
    WAREHOUSE_PATH.mkdir(parents=True, exist_ok=True)
    DB_NAME = f"{name}.duckdb"
    WAREHOUSE_DB_PATH = WAREHOUSE_PATH / DB_NAME
    if WAREHOUSE_DB_PATH.exists():
        return
    if object_exists(client, bucket, DB_NAME):
        print(f"No local warehouse file — downloading {bucket}/{DB_NAME}...")
        client.download_file(bucket, DB_NAME, str(WAREHOUSE_DB_PATH))
    else:
        print(f"No local warehouse file and none in {bucket} yet — starting fresh.")


def push_warehouse(client, name, bucket=BUCKET_EXTRACTED) -> None:
    DB_NAME = f"{name}.duckdb"
    WAREHOUSE_DB_PATH = WAREHOUSE_PATH / DB_NAME
    if not WAREHOUSE_DB_PATH.exists():
        return
    client.upload_file(str(WAREHOUSE_DB_PATH), bucket, DB_NAME)
    print(f"Uploaded {WAREHOUSE_DB_PATH.name} -> {bucket}/{DB_NAME}")
