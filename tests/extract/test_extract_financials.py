import json

import duckdb
import pandas as pd

from src.extract.extract_financials import (
    FACT_DIVIDENDS,
    FACT_STATEMENTS,
    INGESTED_FINANCIALS_TABLE,
    ensure_tables,
    extract_financials,
    list_financials_symbols,
    upsert_financials_data,
)
from src.storage.warehouse import already_ingested, mark_ingested


def test_list_financials_symbols_lists_json_files(s3_client):
    s3_client.put_object(Bucket="cse-scraped", Key="financials/IAM.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="financials/ATW.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="financials/notes.txt", Body=b"x")

    symbols = list_financials_symbols(s3_client)
    assert symbols == ["ATW", "IAM"]


def test_mark_ingested_tracks_symbols():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert already_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM") is False

    mark_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM")
    assert already_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM") is True
    con.close()


def test_extract_financials_parses_statements_and_dividends(s3_client, fixtures_dir):
    fixture_path = fixtures_dir / "tv_financials_sample.json"
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="financials/IAM.json",
        Body=fixture_path.read_bytes(),
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)

    result = extract_financials(con, s3_client, "IAM")
    assert result is True

    statements = con.execute(
        "SELECT fiscal_period, metric, value FROM fact_statements "
        "WHERE symbol = 'IAM' AND metric = 'total_revenue' ORDER BY fiscal_period"
    ).fetchall()
    assert statements == [
        ("2022", "total_revenue", 1000.0),
        ("2023", "total_revenue", 1200.0),
    ]

    dividends = con.execute(
        "SELECT dividend_amount FROM fact_dividends "
        "WHERE symbol = 'IAM' ORDER BY dividend_ex_date"
    ).fetchall()
    assert [row[0] for row in dividends] == [10.0, 12.0]
    con.close()


def test_extract_financials_replaces_rows_on_rerun_instead_of_duplicating(
        s3_client, fixtures_dir
    ):
    fixture_path = fixtures_dir / "tv_financials_sample.json"
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="financials/IAM.json",
        Body=fixture_path.read_bytes(),
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)

    extract_financials(con, s3_client, "IAM")
    statements_after_first = con.execute(
        "SELECT COUNT(*) FROM fact_statements WHERE symbol = 'IAM'"
    ).fetchone()[0]
    dividends_after_first = con.execute(
        "SELECT COUNT(*) FROM fact_dividends WHERE symbol = 'IAM'"
    ).fetchone()[0]

    extract_financials(con, s3_client, "IAM")
    statements_after_second = con.execute(
        "SELECT COUNT(*) FROM fact_statements WHERE symbol = 'IAM'"
    ).fetchone()[0]
    dividends_after_second = con.execute(
        "SELECT COUNT(*) FROM fact_dividends WHERE symbol = 'IAM'"
    ).fetchone()[0]

    assert statements_after_first > 0
    assert dividends_after_first > 0
    assert statements_after_second == statements_after_first
    assert dividends_after_second == dividends_after_first
    con.close()


def test_upsert_financials_data_replaces_only_target_symbol():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    con.execute(
        "INSERT INTO fact_statements VALUES ('ATW', '2023', 'total_revenue', 999.0)"
    )
    con.execute(
        "INSERT INTO fact_dividends VALUES ('ATW', '2023-01-01', '2023-02-01', "
        "'Regular Cash', 5.0)"
    )

    statements = pd.DataFrame(
        [{"symbol": "IAM", "fiscal_period": "2023", "metric": "total_revenue",
          "value": 1200.0}]
    )
    dividends = pd.DataFrame(
        [{"symbol": "IAM", "dividend_ex_date": pd.Timestamp("2023-01-01"),
          "dividend_payment_date": pd.Timestamp("2023-02-01"),
          "dividend_type": "Regular Cash", "dividend_amount": 12.0}]
    )

    wrote = upsert_financials_data(con, "IAM", statements, dividends)
    assert wrote is True

    atw_statements = con.execute(
        f"SELECT COUNT(*) FROM {FACT_STATEMENTS} WHERE symbol = 'ATW'"
    ).fetchone()[0]
    atw_dividends = con.execute(
        f"SELECT COUNT(*) FROM {FACT_DIVIDENDS} WHERE symbol = 'ATW'"
    ).fetchone()[0]
    iam_statements = con.execute(
        f"SELECT COUNT(*) FROM {FACT_STATEMENTS} WHERE symbol = 'IAM'"
    ).fetchone()[0]

    assert atw_statements == 1
    assert atw_dividends == 1
    assert iam_statements == 1
    con.close()


def test_extract_financials_returns_false_when_no_matching_block(s3_client):
    payload = json.dumps({"financial_data": [{"data": {"p": [{"v": {}}]}}]}).encode(
        "utf-8"
    )
    s3_client.put_object(
        Bucket="cse-scraped", Key="financials/XYZ.json", Body=payload
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert extract_financials(con, s3_client, "XYZ") is False
    assert (
        con.execute("SELECT COUNT(*) FROM fact_statements").fetchone()[0]
        == 0
    )
    con.close()


def test_ensure_tables_backfills_ingested_table_from_existing_statements():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    con.execute(
        "INSERT INTO fact_statements VALUES ('IAM', '2023', 'total_revenue', 1000.0)"
    )

    ensure_tables(con)

    assert already_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM") is True
    con.close()


def test_extract_financials_marks_symbol_ingested(s3_client, fixtures_dir):
    fixture_path = fixtures_dir / "tv_financials_sample.json"
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="financials/IAM.json",
        Body=fixture_path.read_bytes(),
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)
    extract_financials(con, s3_client, "IAM")

    assert already_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM") is True

    row_count = con.execute("SELECT COUNT(*) FROM fact_statements").fetchone()[0]
    assert row_count > 0
    con.close()
