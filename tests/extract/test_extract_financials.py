import json

import duckdb

from src.extract.extract_financials import (
    INGESTED_FINANCIALS_TABLE,
    ensure_tables,
    extract_financials,
    list_financials_symbols,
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
