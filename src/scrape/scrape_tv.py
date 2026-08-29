import io
import logging
import time

import duckdb
import pandas as pd
from botocore.exceptions import ClientError
from tvDatafeed import Interval, TvDatafeed

from src.constants import BUCKET_READY, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

WAREHOUSE_NAME = "tv_ohlcv"
TYPE_INFO = {
    "stocks": "fact_stock_ohlcv",
    "indices": "fact_index_ohlcv",
}

logger = logging.getLogger(__name__)


def tv_get_hist(
        tv: TvDatafeed,
        symbol: str,
        exchange: str,
        interval: Interval,
        n_bars: int,
        max_retries: int = 5,
        wait_seconds: int = 5,
    ):
    for attempt in range(max_retries):
        try:
            df = tv.get_hist(
                symbol=symbol, exchange=exchange, interval=interval, n_bars=n_bars
            )
            if df is not None:
                required_columns = ["open", "high", "low", "close", "volume"]
                if not df.empty:
                    for col in required_columns:
                        if col in df.columns:
                            df[col] = pd.to_numeric(df[col], errors="coerce")
                    df = df.dropna(subset=required_columns)
                return df
        except Exception:
            logger.exception(
                f"tv.get_hist() exception for symbol={symbol}, exchange={exchange}, "
                f"attempt {attempt + 1}/{max_retries}. Retrying in {wait_seconds} seconds..."
            )
            time.sleep(wait_seconds)
            continue

        logger.warning(
            f"tv.get_hist() returned None for symbol={symbol} exchange={exchange}, "
            f"attempt {attempt + 1}/{max_retries}. Retrying in {wait_seconds} seconds..."
        )
        time.sleep(wait_seconds)
    logger.warning(
        f"tv.get_hist() repeatedly failed for symbol={symbol}, exchange={exchange}. Giving up."
    )
    return None


def load_info_csv(client) -> pd.DataFrame:
    try:
        info_bytes = client.get_object(Bucket=BUCKET_READY, Key="info.csv")[
            "Body"
        ].read()
    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code", "")
        if error_code in ("404", "NoSuchKey", "NotFound"):
            raise RuntimeError(
                f"{BUCKET_READY}/info.csv not found. Run `python -m src.storage.migrate_raw` "
                "first to upload it."
            ) from e
        raise
    return pd.read_csv(io.BytesIO(info_bytes))


def ensure_table(con, table: str) -> None:
    con.execute(f"""
        CREATE TABLE IF NOT EXISTS {table} (
            Symbol VARCHAR,
            Exchange VARCHAR,
            Asset VARCHAR,
            Time DATE,
            Open DOUBLE,
            High DOUBLE,
            Low DOUBLE,
            Close DOUBLE,
            Volume DOUBLE
        )
    """)


def latest_date_for_symbol(con, table: str, symbol: str):
    row = con.execute(
        f"SELECT MAX(Time) FROM {table} WHERE Symbol = ?", [symbol]
    ).fetchone()
    return row[0] if row else None


def upsert_symbol_data(con, table: str, symbol: str, df: pd.DataFrame) -> bool:
    if df.empty:
        return False
    times = df["Time"].tolist()
    placeholders = ",".join(["?"] * len(times))
    con.execute(
        f"DELETE FROM {table} WHERE Symbol = ? AND Time IN ({placeholders})",
        [symbol, *times],
    )
    con.execute(f"INSERT INTO {table} SELECT * FROM df")
    return True


def fetch_symbol(
        tv: TvDatafeed,
        con,
        table: str,
        exchange: str,
        symbol: str,
        asset: str,
        col_rename: dict,
    ) -> bool:
    latest_date = latest_date_for_symbol(con, table, symbol)
    today = pd.to_datetime("today").date()
    n_bars = 5000 if latest_date is None else max((today - latest_date).days, 1)

    df = tv_get_hist(
        tv, symbol=symbol, exchange=exchange, interval=Interval.in_daily, n_bars=n_bars
    )
    if df is None or df.empty:
        logger.warning(
            f"Failed to retrieve data for {symbol} after several retries. Skipping."
        )
        return False

    if "symbol" in df.columns:
        df = df.reset_index().drop(columns="symbol")
    else:
        df = df.reset_index()

    df = df.rename(columns=col_rename)
    df["Time"] = pd.to_datetime(df["Time"]).dt.date
    df = df.drop_duplicates(subset=["Time"]).sort_values("Time")

    df["Symbol"] = symbol
    df["Exchange"] = exchange
    df["Asset"] = asset
    df = df[
        [
            "Symbol",
            "Exchange",
            "Asset",
            "Time",
            "Open",
            "High",
            "Low",
            "Close",
            "Volume",
        ]
    ]

    return upsert_symbol_data(con, table, symbol, df)


def main():
    setup_logging("scrape_tv")
    col_rename = {
        "datetime": "Time",
        "open": "Open",
        "high": "High",
        "low": "Low",
        "close": "Close",
        "volume": "Volume",
    }

    client = get_client()
    df_info = load_info_csv(client)

    pull_warehouse(client, WAREHOUSE_NAME, BUCKET_READY)
    con = duckdb.connect(
        str(ROOT_PATH / "data" / "warehouse" / f"{WAREHOUSE_NAME}.duckdb")
    )
    for table in TYPE_INFO.values():
        ensure_table(con, table)

    changed = False

    tv = TvDatafeed()

    for info in df_info.to_dict(orient="records"):
        exchange = info["Exchange"]
        symbol = info["Symbol"]
        type_ = info["Type"]
        asset = info["Asset"]

        if type_ not in TYPE_INFO:
            continue

        logger.info(f"Fetching {asset}")
        wrote = fetch_symbol(
            tv, con, TYPE_INFO[type_], exchange, symbol, asset, col_rename
        )
        changed = changed or wrote
        time.sleep(2.0)

    con.close()

    if changed:
        push_warehouse(client, WAREHOUSE_NAME, BUCKET_READY)
    else:
        logger.info("Nothing new — warehouse file not re-uploaded.")


if __name__ == "__main__":
    main()
