import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

APP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = APP_DIR.parent

sys.path.insert(0, str(REPO_ROOT))

from src.constants import (  # noqa: E402
    BUCKET_EXTRACTED,
    BUCKET_READY,
    BUCKET_SCRAPED,
    ISIN_CHANGE,
    NAME_CHANGE,
)
from src.storage.client import get_client, object_exists  # noqa: E402

APP_DATA_DIR = APP_DIR / "data"

FULL_SYNC_FILES = [
    (BUCKET_READY, "info.csv", "info.csv"),
    (BUCKET_READY, "market.duckdb", "market.duckdb"),
    (BUCKET_READY, "fundamental.duckdb", "fundamental.duckdb"),
    (BUCKET_READY, "ohlcv.duckdb", "ohlcv.duckdb"),
    (BUCKET_EXTRACTED, "financials.duckdb", "financials.duckdb"),
    (BUCKET_SCRAPED, "holidays/holidays.duckdb", "holidays.duckdb"),
]

LIVE_SYNC_FILES = [
    (BUCKET_SCRAPED, "live/live_market.duckdb", "live_market.duckdb"),
]

logger = logging.getLogger(__name__)


def download_fresh(client, bucket: str, key: str, local_name: str) -> bool:
    if not object_exists(client, bucket, key):
        logger.warning(f"{bucket}/{key} not found — skipping (will retry next sync)")
        return False

    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    dest = APP_DATA_DIR / local_name
    tmp = dest.with_name(dest.name + ".tmp")
    client.download_file(bucket, key, str(tmp))
    tmp.replace(dest)
    logger.info(f"Synced {bucket}/{key} -> {dest}")
    return True


def write_constant_seed(rows: dict[str, str], columns: list[str], filename: str) -> None:
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows.items(), columns=columns)
    df.to_csv(APP_DATA_DIR / filename, index=False)
    logger.info(f"Wrote {len(df)} row(s) -> {filename}")


def sync_full(client) -> None:
    for bucket, key, local_name in FULL_SYNC_FILES:
        download_fresh(client, bucket, key, local_name)
    write_constant_seed(NAME_CHANGE, ["old_name", "new_name"], "name_changes.csv")
    write_constant_seed(ISIN_CHANGE, ["old_isin", "new_isin"], "isin_changes.csv")


def sync_live(client) -> None:
    for bucket, key, local_name in LIVE_SYNC_FILES:
        download_fresh(client, bucket, key, local_name)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Refresh the local warehouse copies this app reads from."
    )
    parser.add_argument(
        "--live-only",
        action="store_true",
        help="Only sync live_market.duckdb (for the every-15-minutes trading-hours cadence).",
    )
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args()
    client = get_client()
    if args.live_only:
        sync_live(client)
    else:
        sync_full(client)


if __name__ == "__main__":
    main()
