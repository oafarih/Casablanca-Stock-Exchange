import io
from unittest.mock import MagicMock

import duckdb
import pandas as pd
import pytest

from src.scrape.scrape_tv import (
    ensure_table,
    fetch_symbol,
    latest_date_for_symbol,
    load_info_csv,
    tv_get_hist,
    upsert_symbol_data,
)

COL_RENAME = {
    "datetime": "Time",
    "open": "Open",
    "high": "High",
    "low": "Low",
    "close": "Close",
    "volume": "Volume",
}


def test_load_info_csv_reads_from_bucket(s3_client):
    df_info = pd.DataFrame(
        [{"Exchange": "CSE", "Symbol": "IAM", "Type": "stocks", "Asset": "IAM"}]
    )
    buf = io.BytesIO()
    df_info.to_csv(buf, index=False)
    s3_client.put_object(Bucket="cse-ready", Key="info.csv", Body=buf.getvalue())

    loaded = load_info_csv(s3_client)
    assert loaded.iloc[0]["Symbol"] == "IAM"


def test_load_info_csv_raises_with_helpful_message_when_missing(s3_client):
    with pytest.raises(RuntimeError, match="migrate_raw"):
        load_info_csv(s3_client)


def test_ensure_table_is_idempotent():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")
    ensure_table(con, "fact_stock_ohlcv")
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert "fact_stock_ohlcv" in tables
    con.close()


def test_latest_date_for_symbol_returns_max_date():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")
    con.execute(
        "INSERT INTO fact_stock_ohlcv VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ["IAM", "CSE", "IAM", "2025-01-10", 1, 1, 1, 1, 100],
    )
    con.execute(
        "INSERT INTO fact_stock_ohlcv VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ["IAM", "CSE", "IAM", "2025-01-12", 1, 1, 1, 1, 100],
    )
    latest = latest_date_for_symbol(con, "fact_stock_ohlcv", "IAM")
    assert str(latest) == "2025-01-12"
    con.close()


def test_latest_date_for_symbol_none_when_no_rows():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")
    assert latest_date_for_symbol(con, "fact_stock_ohlcv", "IAM") is None
    con.close()


def test_upsert_symbol_data_replaces_overlapping_dates():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")

    df1 = pd.DataFrame(
        [
            {
                "Symbol": "IAM",
                "Exchange": "CSE",
                "Asset": "IAM",
                "Time": pd.Timestamp("2025-01-10").date(),
                "Open": 1,
                "High": 1,
                "Low": 1,
                "Close": 1,
                "Volume": 100,
            }
        ]
    )
    assert upsert_symbol_data(con, "fact_stock_ohlcv", "IAM", df1) is True

    df2 = pd.DataFrame(
        [
            {
                "Symbol": "IAM",
                "Exchange": "CSE",
                "Asset": "IAM",
                "Time": pd.Timestamp("2025-01-10").date(),
                "Open": 2,
                "High": 2,
                "Low": 2,
                "Close": 2,
                "Volume": 200,
            }
        ]
    )
    upsert_symbol_data(con, "fact_stock_ohlcv", "IAM", df2)

    rows = con.execute(
        "SELECT Close FROM fact_stock_ohlcv WHERE Symbol = 'IAM'"
    ).fetchall()
    assert rows == [(2.0,)]
    con.close()


def test_upsert_symbol_data_returns_false_for_empty_frame():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")
    assert upsert_symbol_data(con, "fact_stock_ohlcv", "IAM", pd.DataFrame()) is False
    con.close()


def test_tv_get_hist_retries_then_succeeds():
    tv = MagicMock()
    good_df = pd.DataFrame(
        {"open": [1.0], "high": [1.0], "low": [1.0], "close": [1.0], "volume": [100.0]}
    )
    tv.get_hist.side_effect = [Exception("boom"), good_df]

    result = tv_get_hist(
        tv, "IAM", "CSE", interval="1D", n_bars=5000, max_retries=3, wait_seconds=0
    )
    assert result is not None
    assert tv.get_hist.call_count == 2


def test_tv_get_hist_gives_up_after_max_retries():
    tv = MagicMock()
    tv.get_hist.side_effect = Exception("boom")

    result = tv_get_hist(
        tv, "IAM", "CSE", interval="1D", n_bars=5000, max_retries=2, wait_seconds=0
    )
    assert result is None
    assert tv.get_hist.call_count == 2


def test_fetch_symbol_upserts_data_from_tv():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")

    tv = MagicMock()
    tv.get_hist.return_value = pd.DataFrame(
        {
            "symbol": ["CSE:IAM"],
            "datetime": [pd.Timestamp("2025-01-10")],
            "open": [100.0],
            "high": [101.0],
            "low": [99.0],
            "close": [100.5],
            "volume": [1000.0],
        }
    )

    wrote = fetch_symbol(
        tv, con, "fact_stock_ohlcv", "CSE", "IAM", "ITISSALAT AL-MAGHRIB", COL_RENAME
    )
    assert wrote is True

    row = con.execute(
        "SELECT Asset, Close FROM fact_stock_ohlcv WHERE Symbol = 'IAM'"
    ).fetchone()
    assert row == ("ITISSALAT AL-MAGHRIB", 100.5)
    con.close()


def test_fetch_symbol_returns_false_when_no_data():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock_ohlcv")

    tv = MagicMock()
    tv.get_hist.return_value = None

    wrote = fetch_symbol(
        tv, con, "fact_stock_ohlcv", "CSE", "IAM", "ITISSALAT AL-MAGHRIB", COL_RENAME
    )
    assert wrote is False
    con.close()
