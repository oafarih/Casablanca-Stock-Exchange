from src.constants import ROOT_PATH, BUCKET_EXTRACTED
from src.storage.client import object_exists

WAREHOUSE_PATH = ROOT_PATH / "data" / "warehouse"

def pull_warehouse(client, name, bucket, key=None) -> None:
    WAREHOUSE_PATH.mkdir(parents=True, exist_ok=True)
    DB_NAME = f"{name}.duckdb"
    WAREHOUSE_DB_PATH = WAREHOUSE_PATH / DB_NAME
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
    WAREHOUSE_DB_PATH = WAREHOUSE_PATH / DB_NAME
    if not WAREHOUSE_DB_PATH.exists():
        return
    remote_key = key or DB_NAME
    client.upload_file(str(WAREHOUSE_DB_PATH), bucket, remote_key)
    print(f"Uploaded {WAREHOUSE_DB_PATH.name} -> {bucket}/{remote_key}")
