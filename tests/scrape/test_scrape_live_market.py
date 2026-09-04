import io
from datetime import datetime

import duckdb
import pandas as pd
import pytest
import responses

from src.scrape.scrape_live_market import (
    CASABLANCA_TZ,
    FACT_LIVE_ACTIONS,
    FACT_LIVE_TRANSACTIONS,
    LIVE_MARKET_KEY,
    LIVE_MARKET_URL,
    LIVE_TRANSACTIONS_URL,
    ensure_table,
    ensure_transactions_table,
    filter_to_symbols,
    insert_actions,
    known_stock_symbols,
    parse_live_market,
    parse_live_transactions,
    run,
    upsert_transactions,
)

SCRAPED_AT = datetime(2026, 9, 2, 10, 56, tzinfo=CASABLANCA_TZ)


def _put_info_csv(s3_client, symbols) -> None:
    df_info = pd.DataFrame(
        [{"exchange": "CSE", "symbol": s, "type": "stock", "asset": s} for s in symbols]
    )
    buf = io.BytesIO()
    df_info.to_csv(buf, index=False)
    s3_client.put_object(Bucket="cse-ready", Key="info.csv", Body=buf.getvalue())


def test_parse_live_market_extracts_rows(fixtures_dir):
    html = (fixtures_dir / "live_market_actions.html").read_text(encoding="utf-8")
    df = parse_live_market(html, SCRAPED_AT)

    assert len(df) == 2
    assert "ce_code" not in df.columns
    row = df.iloc[0]
    assert row["symbol"] == "ADH"
    assert row["asset"] == "DOUJA PROMOTION GROUPE ADDOHA SA"
    assert row["sector"] == "Participation et promotion immobilières"
    assert row["compartment"] == "Principal A"
    assert row["status"] == "T"
    assert row["open"] == 35.8
    assert row["high"] == 35.8
    assert row["low"] == 35.11
    assert row["close"] == 35.6
    assert row["reference"] == 35.57
    assert row["change_pct"] == pytest.approx(0.0843407366)
    assert row["turnover_mad"] == 131278.12
    assert row["quantity"] == 3685
    assert row["nb_transactions"] == 37
    assert row["market_cap"] == 14330824642.4
    assert row["shares_outstanding"] == 402551254
    assert row["bid_price"] == 35.12
    assert row["bid_quantity"] == 45
    assert row["ask_price"] == 35.6
    assert row["ask_quantity"] == 199
    assert row["session_status"] == "open"
    assert row["scraped_at"] == SCRAPED_AT


def test_parse_live_market_raises_when_settings_missing():
    with pytest.raises(ValueError):
        parse_live_market("<html><body>no settings here</body></html>", SCRAPED_AT)


def test_insert_actions_appends_across_calls(fixtures_dir):
    con = duckdb.connect(":memory:")
    ensure_table(con)
    html = (fixtures_dir / "live_market_actions.html").read_text(encoding="utf-8")

    first = parse_live_market(html, SCRAPED_AT)
    second = parse_live_market(html, datetime(2026, 9, 2, 11, 0, tzinfo=CASABLANCA_TZ))

    inserted_first = insert_actions(con, first)
    inserted_second = insert_actions(con, second)

    assert inserted_first == 2
    assert inserted_second == 2
    assert con.execute(f"SELECT COUNT(*) FROM {FACT_LIVE_ACTIONS}").fetchone()[0] == 4
    assert (
        con.execute(
            f"SELECT COUNT(DISTINCT scraped_at) FROM {FACT_LIVE_ACTIONS}"
        ).fetchone()[0]
        == 2
    )
    con.close()


def test_known_stock_symbols_excludes_non_stock_rows():
    df_info = pd.DataFrame(
        [
            {"exchange": "CSE", "symbol": "ADH", "type": "stock", "asset": "ADH"},
            {"exchange": "CSE", "symbol": "GTM", "type": "stock", "asset": "GTM"},
            {"exchange": "CSE", "symbol": "MASI", "type": "index", "asset": "MASI"},
        ]
    )
    assert known_stock_symbols(df_info) == {"ADH", "GTM"}


def test_filter_to_symbols_keeps_only_known_symbols():
    df = pd.DataFrame([{"symbol": "ADH"}, {"symbol": "ATW"}, {"symbol": "GTM"}])
    filtered = filter_to_symbols(df, {"ADH", "GTM"})
    assert sorted(filtered["symbol"]) == ["ADH", "GTM"]


def test_parse_live_transactions_extracts_rows(fixtures_dir):
    html = (fixtures_dir / "live_market_transactions.html").read_text(encoding="utf-8")
    df = parse_live_transactions(html, SCRAPED_AT)

    assert len(df) == 2
    row = df.iloc[0]
    assert row["symbol"] == "GTM"
    assert row["asset"] == "SGTM S.A"
    assert row["market"] == "Marché central"
    assert row["price"] == 649.8
    assert row["quantity"] == 30
    assert row["turnover_mad"] == 19494
    assert row["trade_time"] == pd.Timestamp("2026-09-02T12:01:56.610000")
    assert row["scraped_at"] == SCRAPED_AT


def _trade(symbol, trade_time, quantity=30, price=649.8):
    return {
        "symbol": symbol,
        "asset": "SGTM S.A",
        "market": "Marché central",
        "price": price,
        "quantity": quantity,
        "turnover_mad": price * quantity,
        "trade_time": pd.Timestamp(trade_time),
        "scraped_at": SCRAPED_AT,
    }


def test_upsert_transactions_replaces_same_day_batch():
    con = duckdb.connect(":memory:")
    ensure_transactions_table(con)
    first_fetch = pd.DataFrame(
        [_trade("GTM", "2026-09-02T09:00:00"), _trade("GTM", "2026-09-02T09:05:00")]
    )
    later_fetch = pd.DataFrame(
        [
            _trade("GTM", "2026-09-02T09:00:00"),
            _trade("GTM", "2026-09-02T09:05:00"),
            _trade("GTM", "2026-09-02T09:10:00"),
        ]
    )

    written_first = upsert_transactions(con, first_fetch)
    written_second = upsert_transactions(con, later_fetch)

    assert written_first == 2
    assert written_second == 3
    assert (
        con.execute(f"SELECT COUNT(*) FROM {FACT_LIVE_TRANSACTIONS}").fetchone()[0]
        == 3
    )
    con.close()


def test_upsert_transactions_preserves_other_days():
    con = duckdb.connect(":memory:")
    ensure_transactions_table(con)
    day1 = pd.DataFrame([_trade("GTM", "2026-09-01T09:00:00")])
    day2 = pd.DataFrame([_trade("GTM", "2026-09-02T09:00:00")])

    upsert_transactions(con, day1)
    upsert_transactions(con, day2)
    upsert_transactions(con, day1)

    rows = con.execute(
        f"SELECT CAST(trade_time AS DATE) FROM {FACT_LIVE_TRANSACTIONS} ORDER BY 1"
    ).fetchall()
    assert [str(r[0]) for r in rows] == ["2026-09-01", "2026-09-02"]
    con.close()


@responses.activate
def test_run_end_to_end_filters_by_info_csv_and_writes_both_tables(
        s3_client, warehouse_path, fixtures_dir
    ):
    actions_html = (fixtures_dir / "live_market_actions.html").read_text(
        encoding="utf-8"
    )
    transactions_html = (fixtures_dir / "live_market_transactions.html").read_text(
        encoding="utf-8"
    )
    responses.add(responses.GET, LIVE_MARKET_URL, body=actions_html, status=200)
    responses.add(
        responses.GET, LIVE_TRANSACTIONS_URL, body=transactions_html, status=200
    )
    _put_info_csv(s3_client, ["ADH", "GTM"])

    run(s3_client)

    con = duckdb.connect(str(warehouse_path / "live_market.duckdb"))
    actions = con.execute(
        f"SELECT symbol, scraped_at FROM {FACT_LIVE_ACTIONS}"
    ).fetchall()
    transactions = con.execute(
        f"SELECT symbol, scraped_at FROM {FACT_LIVE_TRANSACTIONS}"
    ).fetchall()
    con.close()

    assert [r[0] for r in actions] == ["ADH"]
    assert [r[0] for r in transactions] == ["GTM"]

    head = s3_client.head_object(Bucket="cse-scraped", Key=LIVE_MARKET_KEY)
    assert head["ContentLength"] > 0

    expected_scraped_at = datetime.now(CASABLANCA_TZ).replace(tzinfo=None)
    for _, scraped_at in actions + transactions:
        assert scraped_at.tzinfo is None
        assert abs((expected_scraped_at - scraped_at).total_seconds()) < 60
