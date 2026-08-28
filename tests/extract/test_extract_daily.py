import duckdb
import pandas as pd

import src.extract.extract_daily as extract_daily_module
from src.constants import TABLE_TITLES_DAILY
from src.extract.extract_daily import (
    already_ingested,
    check_numeric_or_status,
    clean_numeric_series,
    ensure_tables,
    extract_capital_sector_par,
    extract_one_pdf,
    format_numbers,
    format_transactions_numbers,
    get_table_pages,
    list_daily_pdf_keys,
    process_asset_ohlc,
    process_asset_transactions,
    process_index_close,
)


def test_format_numbers_merges_space_separated_thousands():
    assert format_numbers("3 500,00 100 T") == ["3500,00", "100", "T"]


def test_format_numbers_leaves_plain_integers_alone():
    assert format_numbers("2 500 000 100") == ["2", "500", "000", "100"]


def test_check_numeric_or_status_accepts_status_tokens_and_decimals():
    assert check_numeric_or_status("T") is True
    assert check_numeric_or_status("NT") is True
    assert check_numeric_or_status("S") is True
    assert check_numeric_or_status("-") is True
    assert check_numeric_or_status("3520,00") is True
    assert check_numeric_or_status("PEG") is False
    assert check_numeric_or_status("100") is False


def test_clean_numeric_series_handles_french_decimals_and_dashes():
    series = pd.Series(["3 520,00", "-", "1 000,50"])
    cleaned = clean_numeric_series(series, dash_replacement="0")
    assert cleaned.tolist() == [3520.0, 0.0, 1000.5]


def test_extract_capital_sector_par_finds_sector_token():
    date = pd.to_datetime("2025-01-15")
    line = "AFRIQUIA GAZ MA0000010951 2500000 100 PEG 3 500,00"
    capital, sector, par_value = extract_capital_sector_par(line, date)
    assert sector == "PEG"
    assert par_value == "100"
    assert capital is not None


def test_extract_capital_sector_par_returns_none_when_no_sector_token():
    date = pd.to_datetime("2025-01-15")
    assert extract_capital_sector_par("no sector here", date) == (None, None, None)


def test_process_asset_ohlc_parses_prices_and_falls_back_to_canonical_asset_name():
    date = pd.to_datetime("2025-01-15")
    line = (
        "AFRIQUIA GAZ MA0000010951 2500000 100 PEG "
        "3 500,00 3 520,00 3 550,00 3 480,00 T 3 519,00 3 521,00\n"
    )
    df = process_asset_ohlc(line, date)

    assert len(df) == 1
    row = df.iloc[0]
    assert row["ISIN"] == "MA0000010951"
    assert row["Asset"] == "AFRIQUIA GAZ"
    assert row["Sector_Abbreviation"] == "PEG"
    assert row["Par_Value"] == 100
    assert row["Open"] == 3500.0
    assert row["Close"] == 3520.0
    assert row["High"] == 3550.0
    assert row["Low"] == 3480.0
    assert row["Best_Bid"] == 3519.0
    assert row["Best_Offer"] == 3521.0


def test_process_asset_ohlc_drops_isins_not_in_assets():
    date = pd.to_datetime("2025-01-15")
    line = "UNKNOWN CO MA0000019999 100 100 PEG 1 000,00 T 999,00 1 001,00\n"
    df = process_asset_ohlc(line, date)
    assert df.empty


def test_process_asset_ohlc_returns_empty_frame_for_no_matches():
    df = process_asset_ohlc("no isin on this page\n", pd.to_datetime("2025-01-15"))
    assert df.empty
    assert list(df.columns) == [
        "ISIN",
        "Asset",
        "Number_of_Shares",
        "Sector_Abbreviation",
        "Par_Value",
        "Open",
        "Close",
        "High",
        "Low",
        "Best_Bid",
        "Best_Offer",
    ]


def test_format_transactions_numbers_splits_price_quantity_and_contracts():
    result = format_transactions_numbers("AFRIQUIA GAZ 3 520,00 100 352 000,00 5")
    assert result == {
        "Asset": "AFRIQUIA GAZ",
        "Price": 3520.0,
        "Quantity": 100,
        "Quantity_MAD": 352000.0,
        "Number_of_Contracts": 5,
    }


def test_format_transactions_numbers_returns_none_without_two_decimals():
    assert format_transactions_numbers("AFRIQUIA GAZ 100 5") is None


def test_process_asset_transactions_tags_central_market():
    text = "MARCHE CENTRAL\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n"
    df = process_asset_transactions(text)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["Asset"] == "AFRIQUIA GAZ"
    assert row["Market"] == "Central"
    assert row["Price"] == 3520.0


def test_process_asset_transactions_tags_block_market():
    text = "MARCHE DE BLOCS\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n"
    df = process_asset_transactions(text)
    assert len(df) == 1
    assert df.iloc[0]["Market"] == "Block"


def test_process_asset_transactions_skips_rows_outside_a_market_section():
    text = "OBLIGATIONS\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n"
    df = process_asset_transactions(text)
    assert df.empty


def test_process_asset_transactions_stops_at_total_general():
    text = (
        "MARCHE CENTRAL\n"
        "AFRIQUIA GAZ 3 520,00 100 352 000,00 5\n"
        "TOTAL GENERAL\n"
        "AUTO HALL 1 000,00 10 10 000,00 2\n"
    )
    df = process_asset_transactions(text)
    assert len(df) == 1
    assert df.iloc[0]["Asset"] == "AFRIQUIA GAZ"


def test_process_asset_transactions_no_decimals_returns_empty():
    df = process_asset_transactions("nothing to see here\n")
    assert df.empty


def test_process_index_close_parses_masi_and_masi_20():
    text = "MASI 15 234,56 1,23 %\nMASI 20 12 345,67 0,98 %\n"
    df = process_index_close(text)
    records = {row["Asset"]: row["Close"] for _, row in df.iterrows()}
    assert records["MASI"] == 15234.56
    assert records["MASI 20"] == 12345.67


def test_process_index_close_ignores_non_index_lines():
    text = "SOME RANDOM LINE 1,23 %\nMASI 15 234,56 1,23 %\n"
    df = process_index_close(text)
    assert len(df) == 1
    assert df.iloc[0]["Asset"] == "MASI"


def test_get_table_pages_matches_section_titles():
    content = {
        0: "ACTIONS\nsome table content\n",
        1: "PHYSIONOMIE DES TRANSACTIONS\nrows\n",
        2: "INDICES\nrows\n",
        3: "unrelated page\n",
    }
    pages = get_table_pages(content, TABLE_TITLES_DAILY)
    assert pages["ASSET_TRANSACTIONS"] == [1]
    assert pages["INDEX_PRICE"] == [2]
    assert 0 in pages["ASSET_OHLC"]
    assert (
        3 not in pages["ASSET_OHLC"]
        and 3 not in pages["ASSET_TRANSACTIONS"]
        and 3 not in pages["INDEX_PRICE"]
    )


def test_get_table_pages_actions_title_also_matches_transactions_page():
    content = {0: "PHYSIONOMIE DES TRANSACTIONS\nrows\n"}
    pages = get_table_pages(content, TABLE_TITLES_DAILY)
    assert pages["ASSET_OHLC"] == [0]
    assert pages["ASSET_TRANSACTIONS"] == [0]


def test_get_table_pages_matches_doubled_letter_variant():
    content = {0: "aaccttiioonnss\ngarbled extraction\n"}
    pages = get_table_pages(content, TABLE_TITLES_DAILY)
    assert pages["ASSET_OHLC"] == [0]


def test_already_ingested_tracks_source_keys():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    assert already_ingested(con, "daily_bulletins/2025-01-01_daily_report.pdf") is False

    con.execute(
        "INSERT INTO _ingested_daily (source_key, report_date) VALUES (?, ?)",
        ["daily_bulletins/2025-01-01_daily_report.pdf", "2025-01-01"],
    )
    assert already_ingested(con, "daily_bulletins/2025-01-01_daily_report.pdf") is True
    con.close()


def test_ensure_tables_is_idempotent():
    con = duckdb.connect(":memory:")
    ensure_tables(con)
    ensure_tables(con)
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert {
        "fact_asset_ohlc",
        "fact_asset_transactions",
        "fact_index_close",
        "_ingested_daily",
    }.issubset(tables)


def test_list_daily_pdf_keys_lists_only_pdfs(s3_client):
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="daily_bulletins/2025-01-01_daily_report.pdf",
        Body=b"a",
    )
    s3_client.put_object(
        Bucket="cse-scraped",
        Key="daily_bulletins/2025-01-02_daily_report.pdf",
        Body=b"b",
    )
    s3_client.put_object(
        Bucket="cse-scraped", Key="daily_bulletins/readme.txt", Body=b"c"
    )

    keys = list_daily_pdf_keys(s3_client)
    assert keys == [
        "daily_bulletins/2025-01-01_daily_report.pdf",
        "daily_bulletins/2025-01-02_daily_report.pdf",
    ]


def test_extract_one_pdf_ingests_rows_and_is_idempotent(s3_client, monkeypatch):
    key = "daily_bulletins/2025-01-15_daily_report.pdf"
    s3_client.put_object(Bucket="cse-scraped", Key=key, Body=b"fake-pdf-bytes")

    fake_pages = {
        0: (
            "ACTIONS\n"
            "AFRIQUIA GAZ MA0000010951 2500000 100 PEG "
            "3 500,00 3 520,00 3 550,00 3 480,00 T 3 519,00 3 521,00\n"
        ),
        1: "PHYSIONOMIE DES TRANSACTIONS\nMARCHE CENTRAL\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n",
        2: "INDICES\nMASI 15 234,56 1,23 %\n",
    }
    monkeypatch.setattr(extract_daily_module, "get_text", lambda pdf_source: fake_pages)

    con = duckdb.connect(":memory:")
    ensure_tables(con)

    extract_one_pdf(con, s3_client, key)

    assert con.execute("SELECT COUNT(*) FROM fact_asset_ohlc").fetchone()[0] == 1
    assert (
        con.execute("SELECT COUNT(*) FROM fact_asset_transactions").fetchone()[0] == 1
    )
    assert con.execute("SELECT COUNT(*) FROM fact_index_close").fetchone()[0] == 1
    assert already_ingested(con, key) is True

    pending = [
        k for k in list_daily_pdf_keys(s3_client) if not already_ingested(con, k)
    ]
    assert pending == []
    con.close()
    con.close()
