from src.constants import ROOT_PATH
from src.storage.client import object_exists


def pull_warehouse(client, name, bucket, key=None) -> None:
    warehouse_path = ROOT_PATH / "data" / "warehouse"
    warehouse_path.mkdir(parents=True, exist_ok=True)
    DB_NAME = f"{name}.duckdb"
    WAREHOUSE_DB_PATH = warehouse_path / DB_NAME
    remote_key = key or DB_NAME
    if WAREHOUSE_DB_PATH.exists():
        return
    if object_exists(client, bucket, remote_key):
        print(f"No local warehouse file — downloading {bucket}/{remote_key}...")
        client.download_file(bucket, remote_key, str(WAREHOUSE_DB_PATH))
    else:
        print(f"No local warehouse file and none in {bucket} yet — starting fresh.")


def push_warehouse(client, name, bucket, key=None) -> None:
    DB_NAME = f"{name}.duckdb"
    WAREHOUSE_DB_PATH = ROOT_PATH / "data" / "warehouse" / DB_NAME
    if not WAREHOUSE_DB_PATH.exists():
        return
    remote_key = key or DB_NAME
    client.upload_file(str(WAREHOUSE_DB_PATH), bucket, remote_key)
    print(f"Uploaded {WAREHOUSE_DB_PATH.name} -> {bucket}/{remote_key}")


def ensure_ingested_table(
        con, table_name: str, extra_cols: dict[str, str] | None = None
    ) -> None:
    extra_cols = extra_cols or {}
    extra_cols_sql = "".join(
        f"{col} {sql_type},\n            " for col, sql_type in extra_cols.items()
    )
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            source_key VARCHAR PRIMARY KEY,
            {extra_cols_sql}ingested_at TIMESTAMP DEFAULT current_timestamp
        )
    """)


def already_ingested(con, table_name: str, source_key: str) -> bool:
    row = con.execute(
        f"SELECT 1 FROM {table_name} WHERE source_key = ?", [source_key]
    ).fetchone()
    return row is not None


def mark_ingested(con, table_name: str, source_key: str, **extra_cols) -> None:
    columns = ["source_key", *extra_cols.keys()]
    placeholders = ", ".join(["?"] * len(columns))
    con.execute(
        f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders}) "
        "ON CONFLICT (source_key) DO NOTHING",
        [source_key, *extra_cols.values()],
    )
