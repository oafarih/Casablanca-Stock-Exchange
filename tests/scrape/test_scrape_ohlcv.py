import io
from unittest.mock import MagicMock

import duckdb
import pandas as pd
import pytest

from src.scrape.scrape_ohlcv import (
    ensure_table,
    fetch_symbol,
    latest_date_for_symbol,
    load_info_csv,
    tv_get_hist,
    upsert_symbol_data,
)

COL_RENAME = {
    "datetime": "time",
    "open": "open",
    "high": "high",
    "low": "low",
    "close": "close",
    "volume": "volume",
}


def test_load_info_csv_reads_from_bucket(s3_client):
    df_info = pd.DataFrame(
        [{"exchange": "CSE", "symbol": "IAM", "type": "stock", "asset": "IAM"}]
    )
    buf = io.BytesIO()
    df_info.to_csv(buf, index=False)
    s3_client.put_object(Bucket="cse-ready", Key="info.csv", Body=buf.getvalue())

    loaded = load_info_csv(s3_client)
    assert loaded.iloc[0]["symbol"] == "IAM"


def test_load_info_csv_raises_with_helpful_message_when_missing(s3_client):
    with pytest.raises(RuntimeError, match="migrate_raw"):
        load_info_csv(s3_client)


def test_ensure_table_is_idempotent():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock")
    ensure_table(con, "fact_stock")
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert "fact_stock" in tables
    con.close()


def test_latest_date_for_symbol_returns_max_date():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock")
    con.execute(
        "INSERT INTO fact_stock VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ["IAM", "CSE", "IAM", "2025-01-10", 1, 1, 1, 1, 100],
    )
    con.execute(
        "INSERT INTO fact_stock VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ["IAM", "CSE", "IAM", "2025-01-12", 1, 1, 1, 1, 100],
    )
    latest = latest_date_for_symbol(con, "fact_stock", "IAM")
    assert str(latest) == "2025-01-12"
    con.close()


def test_latest_date_for_symbol_none_when_no_rows():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock")
    assert latest_date_for_symbol(con, "fact_stock", "IAM") is None
    con.close()


def test_upsert_symbol_data_replaces_overlapping_dates():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock")

    df1 = pd.DataFrame(
        [
            {
                "symbol": "IAM",
                "exchange": "CSE",
                "asset": "IAM",
                "time": pd.Timestamp("2025-01-10").date(),
                "open": 1,
                "high": 1,
                "low": 1,
                "close": 1,
                "volume": 100,
            }
        ]
    )
    assert upsert_symbol_data(con, "fact_stock", "IAM", df1) is True

    df2 = pd.DataFrame(
        [
            {
                "symbol": "IAM",
                "exchange": "CSE",
                "asset": "IAM",
                "time": pd.Timestamp("2025-01-10").date(),
                "open": 2,
                "high": 2,
                "low": 2,
                "close": 2,
                "volume": 200,
            }
        ]
    )
    upsert_symbol_data(con, "fact_stock", "IAM", df2)

    rows = con.execute(
        "SELECT close FROM fact_stock WHERE symbol = 'IAM'"
    ).fetchall()
    assert rows == [(2.0,)]
    con.close()


def test_upsert_symbol_data_returns_false_for_empty_frame():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock")
    assert upsert_symbol_data(con, "fact_stock", "IAM", pd.DataFrame()) is False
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
    ensure_table(con, "fact_stock")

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
        tv, con, "fact_stock", "CSE", "IAM", "ITISSALAT AL-MAGHRIB", COL_RENAME
    )
    assert wrote is True

    row = con.execute(
        "SELECT asset, close FROM fact_stock WHERE symbol = 'IAM'"
    ).fetchone()
    assert row == ("ITISSALAT AL-MAGHRIB", 100.5)
    con.close()


def test_fetch_symbol_returns_false_when_no_data():
    con = duckdb.connect(":memory:")
    ensure_table(con, "fact_stock")

    tv = MagicMock()
    tv.get_hist.return_value = None

    wrote = fetch_symbol(
        tv, con, "fact_stock", "CSE", "IAM", "ITISSALAT AL-MAGHRIB", COL_RENAME
    )
    assert wrote is False
    con.close()
