from datetime import date

import pandas as pd
import pytest
from sqlalchemy import select

import app.extract.extract_reports as extract_reports_module
from app.constants import TABLE_TITLES_DAILY
from app.db.models import (
    BulletinIndex,
    BulletinPrice,
    BulletinTransaction,
    IngestedReport,
)
from app.db.ops import count_rows, mark_ingested
from app.extract.extract_reports import (
    canonical_asset,
    canonical_index,
    check_numeric_or_status,
    clean_numeric_series,
    extract_capital_sector_par,
    extract_one_pdf,
    forget_reports,
    format_numbers,
    format_transactions_numbers,
    get_table_pages,
    list_report_keys,
    main,
    parse_args,
    pending_keys,
    process_index,
    process_prices,
    process_transactions,
    report_date,
)

FAKE_PAGES = {
    0: (
        "ACTIONS\n"
        "AFRIQUIA GAZ MA0000010951 2500000 100 PEG "
        "3 500,00 3 520,00 3 550,00 3 480,00 T 3 519,00 3 521,00\n"
    ),
    1: "PHYSIONOMIE DES TRANSACTIONS\nMARCHE CENTRAL\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n",
    2: "INDICES\nMASI 15 234,56 1,23 %\n",
}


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


def test_process_prices_parses_prices_and_falls_back_to_canonical_asset_name():
    date = pd.to_datetime("2025-01-15")
    line = (
        "AFRIQUIA GAZ MA0000010951 2500000 100 PEG "
        "3 500,00 3 520,00 3 550,00 3 480,00 T 3 519,00 3 521,00\n"
    )
    df = process_prices(line, date)

    assert len(df) == 1
    row = df.iloc[0]
    assert row["isin"] == "MA0000010951"
    assert row["asset"] == "AFRIQUIA GAZ"
    assert row["sector_abbreviation"] == "PEG"
    assert row["par_value"] == 100
    assert row["open"] == 3500.0
    assert row["close"] == 3520.0
    assert row["high"] == 3550.0
    assert row["low"] == 3480.0
    assert row["best_bid"] == 3519.0
    assert row["best_offer"] == 3521.0


def test_process_prices_keeps_isins_missing_from_the_constants_under_their_bulletin_name():
    date = pd.to_datetime("2025-01-15")
    line = "1000000 100 PEG MA0000019999 UNKNOWN CO 1 000,00 T 999,00 1 001,00\n"
    df = process_prices(line, date)
    assert df[["isin", "asset"]].values.tolist() == [["MA0000019999", "UNKNOWN CO"]]


def test_process_prices_names_removed_assets_from_the_constants():
    date = pd.to_datetime("2015-01-15")
    line = "1000000 100 PEG MA0000010803 STE ANONYME MAROCAINE 150,00 T 149,00 151,00\n"
    df = process_prices(line, date)
    assert df[["isin", "asset"]].values.tolist() == [["MA0000010803", "SAMIR"]]


def test_process_prices_skips_rows_that_are_not_stocks():
    date = pd.to_datetime("2025-01-15")
    line = "1000000 100 PEG MA0000019998 2LCASH FUND 1 000,00 T 999,00 1 001,00\n"
    assert process_prices(line, date).empty


def test_canonical_asset_falls_back_to_the_isin_without_a_name():
    assert canonical_asset("MA0000019999", "") == "MA0000019999"
    assert canonical_asset("MA0000010951", "AFRIQUIA") == "AFRIQUIA GAZ"


def test_process_prices_returns_empty_frame_for_no_matches():
    df = process_prices("no isin on this page\n", pd.to_datetime("2025-01-15"))
    assert df.empty
    assert list(df.columns) == [
        "isin",
        "asset",
        "number_of_shares",
        "sector_abbreviation",
        "par_value",
        "open",
        "close",
        "high",
        "low",
        "best_bid",
        "best_offer",
    ]


def test_format_transactions_numbers_splits_price_quantity_and_contracts():
    result = format_transactions_numbers("AFRIQUIA GAZ 3 520,00 100 352 000,00 5")
    assert result == {
        "asset": "AFRIQUIA GAZ",
        "price": 3520.0,
        "quantity": 100,
        "quantity_mad": 352000.0,
        "number_of_contracts": 5,
    }


def test_format_transactions_numbers_returns_none_without_two_decimals():
    assert format_transactions_numbers("AFRIQUIA GAZ 100 5") is None


def test_process_transactions_tags_central_market():
    text = "MARCHE CENTRAL\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n"
    df = process_transactions(text)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["asset"] == "AFRIQUIA GAZ"
    assert row["market"] == "Central"
    assert row["price"] == 3520.0


def test_process_transactions_tags_block_market():
    text = "MARCHE DE BLOCS\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n"
    df = process_transactions(text)
    assert len(df) == 1
    assert df.iloc[0]["market"] == "Block"


def test_process_transactions_skips_rows_outside_a_market_section():
    text = "OBLIGATIONS\nAFRIQUIA GAZ 3 520,00 100 352 000,00 5\nTOTAL GENERAL\n"
    df = process_transactions(text)
    assert df.empty


def test_process_transactions_stops_at_total_general():
    text = (
        "MARCHE CENTRAL\n"
        "AFRIQUIA GAZ 3 520,00 100 352 000,00 5\n"
        "TOTAL GENERAL\n"
        "AUTO HALL 1 000,00 10 10 000,00 2\n"
    )
    df = process_transactions(text)
    assert len(df) == 1
    assert df.iloc[0]["asset"] == "AFRIQUIA GAZ"


def test_process_transactions_keeps_removed_assets_and_drops_unknown_names():
    text = (
        "MARCHE CENTRAL\n"
        "SAMIR 150,00 100 15 000,00 1\n"
        "UNKNOWN CO 10,00 100 1 000,00 1\n"
        "TOTAL GENERAL\n"
    )
    assert process_transactions(text)["asset"].tolist() == ["SAMIR"]
    assert process_transactions(text, frozenset({"UNKNOWN CO"}))["asset"].tolist() == [
        "UNKNOWN CO"
    ]


def test_process_transactions_no_decimals_returns_empty():
    df = process_transactions("nothing to see here\n")
    assert df.empty


def test_process_index_parses_masi_and_masi_20():
    text = "MASI 15 234,56 1,23 %\nMASI 20 12 345,67 0,98 %\n"
    df = process_index(text)
    records = {row["asset"]: row["close"] for _, row in df.iterrows()}
    assert records["MASI"] == 15234.56
    assert records["MASI 20"] == 12345.67


def test_process_index_maps_old_names_to_todays():
    text = "MSI 20 1 012,34 0,50 %\nASSURANCES 3 456,78 -1,20 %\nBANQUES 2 345,67 0,10 %\n"
    df = process_index(text)
    records = {row["asset"]: row["close"] for _, row in df.iterrows()}
    assert records == {
        "MASI 20": 1012.34,
        "MASI ASSURANCES": 3456.78,
        "MASI BANQUES": 2345.67,
    }


def test_process_index_ignores_unprefixed_sector_lines_once_prefixed_names_appear():
    text = "MASI ASSURANCES 3 456,78 -1,20 %\nBANQUES 99 999 999 25,10 %\n"
    df = process_index(text)
    assert df["asset"].tolist() == ["MASI ASSURANCES"]


def test_process_index_reads_ampersands_as_et():
    text = (
        "SYLVICULTURE & PAPIER 1 234,56 0,50 %\n"
        "BATIMENT & MATERIAUX DE CONSTRUCTION 2 345,67 -0,10 %\n"
    )
    assert process_index(text)["asset"].tolist() == [
        "MASI SYLVICULTURE ET PAPIER",
        "MASI BATIMENT ET MATERIAUX DE CONSTRUCTION",
    ]


def test_process_index_keeps_prefixed_names_written_with_an_ampersand():
    text = "MASI SYLVICULTURE & PAPIER 1 234,56 0,50 %\nBANQUES 99 999 999 25,10 %\n"
    assert process_index(text)["asset"].tolist() == ["MASI SYLVICULTURE ET PAPIER"]


def test_canonical_index_normalizes_case_and_spaces():
    assert canonical_index("masi   20") == ("MASI 20", False)
    assert canonical_index("Assurances") == ("MASI ASSURANCES", True)
    assert canonical_index("MADEX") == ("MADEX", False)
    assert canonical_index("Ingenieries & Biens d'Equipement Industriels") == (
        "MASI INGENIERIES ET BIENS D’EQUIPEMENT INDUSTRIELS",
        True,
    )


def test_process_index_ignores_non_index_lines():
    text = "SOME RANDOM LINE 1,23 %\nMASI 15 234,56 1,23 %\n"
    df = process_index(text)
    assert len(df) == 1
    assert df.iloc[0]["asset"] == "MASI"


def test_get_table_pages_matches_section_titles():
    content = {
        0: "ACTIONS\nsome table content\n",
        1: "PHYSIONOMIE DES TRANSACTIONS\nrows\n",
        2: "INDICES\nrows\n",
        3: "unrelated page\n",
    }
    pages = get_table_pages(content, TABLE_TITLES_DAILY)
    assert pages["TRANSACTIONS"] == [1]
    assert pages["INDEX"] == [2]
    assert 0 in pages["PRICES"]
    assert (
        3 not in pages["PRICES"]
        and 3 not in pages["TRANSACTIONS"]
        and 3 not in pages["INDEX"]
    )


def test_get_table_pages_actions_title_also_matches_transactions_page():
    content = {0: "PHYSIONOMIE DES TRANSACTIONS\nrows\n"}
    pages = get_table_pages(content, TABLE_TITLES_DAILY)
    assert pages["PRICES"] == [0]
    assert pages["TRANSACTIONS"] == [0]


def test_get_table_pages_matches_doubled_letter_variant():
    content = {0: "aaccttiioonnss\ngarbled extraction\n"}
    pages = get_table_pages(content, TABLE_TITLES_DAILY)
    assert pages["PRICES"] == [0]


@pytest.mark.postgres
def test_pending_keys_skips_ingested_reports(pg_engine):
    done = "reports/2025-01-01_daily_report.pdf"
    new = "reports/2025-01-02_daily_report.pdf"
    with pg_engine.begin() as conn:
        mark_ingested(conn, IngestedReport, done, report_date=date(2025, 1, 1))
    assert pending_keys(pg_engine, [done, new]) == [new]


def _write_report(raw_path, key: str) -> None:
    path = raw_path / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"fake-pdf-bytes")


def test_list_report_keys_lists_only_finished_pdfs(tmp_path):
    for name in (
        "2025-01-02_daily_report.pdf",
        "2025-01-01_daily_report.pdf",
        "2025-01-03_daily_report.pdf.tmp",
        "readme.txt",
    ):
        _write_report(tmp_path, f"reports/{name}")

    assert list_report_keys(tmp_path) == [
        "reports/2025-01-01_daily_report.pdf",
        "reports/2025-01-02_daily_report.pdf",
    ]


def test_list_report_keys_is_empty_without_folder(tmp_path):
    assert list_report_keys(tmp_path) == []


@pytest.mark.postgres
def test_extract_one_pdf_ingests_rows_and_is_idempotent(tmp_path, pg_engine, monkeypatch):
    key = "reports/2025-01-15_daily_report.pdf"
    _write_report(tmp_path, key)
    opened = []

    def fake_get_text(pdf_source):
        opened.append(pdf_source)
        return FAKE_PAGES

    monkeypatch.setattr(extract_reports_module, "get_text", fake_get_text)

    assert extract_one_pdf(pg_engine, tmp_path, key) is True
    assert opened == [tmp_path / key]

    with pg_engine.connect() as conn:
        assert count_rows(conn, BulletinPrice) == 1
        assert count_rows(conn, BulletinTransaction) == 1
        assert count_rows(conn, BulletinIndex) == 1
        price = conn.execute(select(BulletinPrice)).one()
        report = conn.execute(select(IngestedReport)).one()
    assert price.date == date(2025, 1, 15)
    assert price.asset == "AFRIQUIA GAZ"
    assert report.report_date == date(2025, 1, 15)
    assert pending_keys(pg_engine, list_report_keys(tmp_path)) == []


@pytest.mark.postgres
def test_extract_one_pdf_rolls_back_and_returns_none_on_failure(
        tmp_path, pg_engine, monkeypatch
    ):
    key = "reports/2025-01-15_daily_report.pdf"
    _write_report(tmp_path, key)
    monkeypatch.setattr(extract_reports_module, "get_text", lambda pdf_source: FAKE_PAGES)
    monkeypatch.setattr(
        extract_reports_module,
        "process_index",
        lambda text: pd.DataFrame({"asset": ["MASI"], "close": ["not a number"]}),
    )

    assert extract_one_pdf(pg_engine, tmp_path, key) is None
    with pg_engine.connect() as conn:
        assert count_rows(conn, BulletinPrice) == 0
    assert pending_keys(pg_engine, [key]) == [key]


def test_report_date_reads_the_file_name():
    assert report_date("reports/2026-11-16_daily_report.pdf") == date(2026, 11, 16)


def test_parse_args_reads_an_optional_redo_date():
    assert parse_args(["--redo-from", "2026-11-16"]).redo_from == date(2026, 11, 16)
    assert parse_args([]).redo_from is None


def test_parse_args_redo_all_starts_from_the_earliest_date():
    assert parse_args(["--redo-all"]).redo_from == date.min
    with pytest.raises(SystemExit):
        parse_args(["--redo-all", "--redo-from", "2026-11-16"])


def _extract_two_days(tmp_path, pg_engine, monkeypatch) -> list[str]:
    keys = ["reports/2025-01-14_daily_report.pdf", "reports/2025-01-15_daily_report.pdf"]
    for key in keys:
        _write_report(tmp_path, key)
    monkeypatch.setattr(extract_reports_module, "get_text", lambda pdf_source: FAKE_PAGES)
    for key in keys:
        extract_one_pdf(pg_engine, tmp_path, key)
    return keys


@pytest.mark.postgres
def test_forget_reports_drops_rows_and_keys_from_the_date_on(tmp_path, pg_engine, monkeypatch):
    first, second = _extract_two_days(tmp_path, pg_engine, monkeypatch)

    assert forget_reports(pg_engine, date(2025, 1, 15)) == 1

    with pg_engine.connect() as conn:
        for model in (BulletinPrice, BulletinTransaction, BulletinIndex):
            assert conn.execute(select(model.date)).scalars().all() == [date(2025, 1, 14)]
    assert pending_keys(pg_engine, [first, second]) == [second]


@pytest.mark.postgres
def test_forget_reports_from_the_earliest_date_drops_everything(tmp_path, pg_engine, monkeypatch):
    first, second = _extract_two_days(tmp_path, pg_engine, monkeypatch)

    assert forget_reports(pg_engine, date.min) == 2

    with pg_engine.connect() as conn:
        for model in (BulletinPrice, BulletinTransaction, BulletinIndex, IngestedReport):
            assert count_rows(conn, model) == 0
    assert pending_keys(pg_engine, [first, second]) == [first, second]


@pytest.mark.postgres
def test_main_extracts_again_from_the_redo_date(tmp_path, pg_engine, monkeypatch):
    _extract_two_days(tmp_path, pg_engine, monkeypatch)
    monkeypatch.setattr(extract_reports_module, "RAW_PATH", tmp_path)
    monkeypatch.setattr(extract_reports_module, "get_engine", lambda: pg_engine)

    assert main() == 0
    assert main(date(2025, 1, 15)) == 1
    with pg_engine.connect() as conn:
        assert count_rows(conn, BulletinPrice) == 2
