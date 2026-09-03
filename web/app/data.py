from pathlib import Path

import duckdb
import pandas as pd

WEB_DIR = Path(__file__).resolve().parents[1]
APP_DATA_DIR = WEB_DIR / "data"


def _read_table(db_file: str, table: str) -> pd.DataFrame:
    con = duckdb.connect(str(APP_DATA_DIR / db_file), read_only=True)
    try:
        return con.execute(f"SELECT * FROM {table}").fetchdf()
    finally:
        con.close()


FACT_MARKET: pd.DataFrame = _read_table("market.duckdb", "fact_market")
FACT_INDEX: pd.DataFrame = _read_table("ohlcv.duckdb", "fact_index")
INFO: pd.DataFrame = pd.read_csv(APP_DATA_DIR / "info.csv")
