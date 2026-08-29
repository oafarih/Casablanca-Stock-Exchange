import json

import duckdb

from src.extract.extract_financials import (
    INGESTED_FINANCIALS_TABLE,
    already_extracted,
    ensure_tables,
    extract_financials,
    list_financials_symbols,
)
from src.storage.warehouse import mark_ingested


def test_list_financials_symbols_lists_json_files(s3_client):
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/IAM.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/ATW.json", Body=b"{}")
    s3_client.put_object(Bucket="cse-scraped", Key="tv_financials/notes.txt", Body=b"x")

    symbols = list_financials_symbols(s3_client)
    assert symbols == ["ATW", "IAM"]


def test_already_extracted_tracks_symbols():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert already_extracted(con, "IAM") is False

    mark_ingested(con, INGESTED_FINANCIALS_TABLE, "IAM")
    assert already_extracted(con, "IAM") is True
    con.close()


def test_extract_financials_parses_statements_and_dividends(s3_client, fixtures_dir):
    fixture_path = fixtures_dir / "tv_financials_sample.json"
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="tv_financials/IAM.json",
        Body=fixture_path.read_bytes(),
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)

    result = extract_financials(con, s3_client, "IAM")
    assert result is True

    statements = con.execute(
        "SELECT fiscal_period, metric, value FROM fact_financials_statements "
        "WHERE Symbol = 'IAM' AND metric = 'total_revenue' ORDER BY fiscal_period"
    ).fetchall()
    assert statements == [
        ("2022", "total_revenue", 1000.0),
        ("2023", "total_revenue", 1200.0),
    ]

    dividends = con.execute(
        "SELECT dividend_amount FROM fact_financials_dividends "
        "WHERE Symbol = 'IAM' ORDER BY dividend_ex_date"
    ).fetchall()
    assert [row[0] for row in dividends] == [10.0, 12.0]
    con.close()


def test_extract_financials_returns_false_when_no_matching_block(s3_client):
    payload = json.dumps({"financial_data": [{"data": {"p": [{"v": {}}]}}]}).encode(
        "utf-8"
    )
    s3_client.put_object(
        Bucket="cse-scraped", Key="tv_financials/XYZ.json", Body=payload
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert extract_financials(con, s3_client, "XYZ") is False
    assert (
        con.execute("SELECT COUNT(*) FROM fact_financials_statements").fetchone()[0]
        == 0
    )
    con.close()


def test_ensure_tables_backfills_ingested_table_from_existing_statements():
    # Simulates a pre-existing production warehouse populated before the
    # _ingested_financials table existed: rows already sit in
    # fact_financials_statements, but mark_ingested()/extract_financials()
    # were never called for that symbol in this process.
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    con.execute(
        "INSERT INTO fact_financials_statements VALUES ('IAM', '2023', 'total_revenue', 1000.0)"
    )

    # Re-running ensure_tables (as main() does on every invocation) must
    # backfill the ingestion tracker from the data already present, so the
    # symbol isn't re-extracted and duplicated.
    ensure_tables(con)

    assert already_extracted(con, "IAM") is True
    con.close()


def test_extract_financials_is_idempotent_via_already_extracted(
    s3_client, fixtures_dir
):
    fixture_path = fixtures_dir / "tv_financials_sample.json"
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="tv_financials/IAM.json",
        Body=fixture_path.read_bytes(),
    )

    con = duckdb.connect(":memory:")
    ensure_tables(con)
    extract_financials(con, s3_client, "IAM")

    symbols = list_financials_symbols(s3_client)
    pending = [s for s in symbols if not already_extracted(con, s)]
    assert pending == []

    row_count_before = con.execute(
        "SELECT COUNT(*) FROM fact_financials_statements"
    ).fetchone()[0]
    assert row_count_before > 0
    con.close()
