import datetime as dt

import pandas as pd
import pytest
from sqlalchemy import insert, select

from app.db.models import (
    Asset,
    BulletinPrice,
    BulletinTransaction,
    CorporateAction,
    MarketDaily,
    MarketOrder,
)
from app.db.ops import count_rows
from app.transform.process_market import ProcessMarket

DATES = ["2025-01-13", "2025-01-14", "2025-01-15"]


@pytest.fixture
def process_market():
    df_info = pd.DataFrame(
        [
            {
                "asset": "AFRIQUIA GAZ",
                "symbol": "GAZ",
                "sector": "Petrole",
                "sector_abbreviation": "PEG",
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "symbol": "ATW",
                "sector": "Banques",
                "sector_abbreviation": "BAN",
            },
            {
                "asset": "AUTO HALL",
                "symbol": "ATH",
                "sector": "Distributeurs",
                "sector_abbreviation": "DIS",
            },
        ]
    )

    df_prices = pd.DataFrame(
        [
            {
                "asset": "AFRIQUIA GAZ",
                "sector_abbreviation": "PEG",
                "date": DATES[0],
                "par_value": 100,
                "number_of_shares": 2_000_000,
                "open": 500,
                "high": 505,
                "low": 495,
                "close": 500,
                "best_bid": 499,
                "best_offer": 501,
            },
            {
                "asset": "AFRIQUIA GAZ",
                "sector_abbreviation": "PEG",
                "date": DATES[1],
                "par_value": 100,
                "number_of_shares": 2_000_000,
                "open": 500,
                "high": 510,
                "low": 498,
                "close": 505,
                "best_bid": 504,
                "best_offer": 506,
            },
            {
                "asset": "AFRIQUIA GAZ",
                "sector_abbreviation": "PEG",
                "date": DATES[2],
                "par_value": 100,
                "number_of_shares": 2_000_000,
                "open": 505,
                "high": 512,
                "low": 500,
                "close": 508,
                "best_bid": 507,
                "best_offer": 509,
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "sector_abbreviation": "BAN",
                "date": DATES[0],
                "par_value": 100,
                "number_of_shares": 1_000_000,
                "open": 118,
                "high": 121,
                "low": 117,
                "close": 120,
                "best_bid": 119,
                "best_offer": 121,
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "sector_abbreviation": "BAN",
                "date": DATES[1],
                "par_value": 100,
                "number_of_shares": 1_000_000,
                "open": 100,
                "high": 102,
                "low": 99,
                "close": 100,
                "best_bid": 99,
                "best_offer": 101,
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "sector_abbreviation": "BAN",
                "date": DATES[2],
                "par_value": 100,
                "number_of_shares": 1_200_000,
                "open": 104,
                "high": 106,
                "low": 103,
                "close": 105,
                "best_bid": 104,
                "best_offer": 106,
            },
            {
                "asset": "AUTO HALL",
                "sector_abbreviation": "DIS",
                "date": DATES[0],
                "par_value": 100,
                "number_of_shares": 500_000,
                "open": 198,
                "high": 202,
                "low": 197,
                "close": 200,
                "best_bid": 199,
                "best_offer": 201,
            },
            {
                "asset": "AUTO HALL",
                "sector_abbreviation": "DIS",
                "date": DATES[1],
                "par_value": 50,
                "number_of_shares": 1_000_000,
                "open": 103,
                "high": 106,
                "low": 102,
                "close": 105,
                "best_bid": 104,
                "best_offer": 106,
            },
            {
                "asset": "AUTO HALL",
                "sector_abbreviation": "DIS",
                "date": DATES[2],
                "par_value": 50,
                "number_of_shares": 1_000_000,
                "open": 105,
                "high": 109,
                "low": 104,
                "close": 108,
                "best_bid": 107,
                "best_offer": 109,
            },
        ]
    )

    df_transactions = pd.DataFrame(
        [
            {
                "asset": "AFRIQUIA GAZ",
                "date": DATES[0],
                "market": "Central",
                "price": 500,
                "quantity": 1000,
                "quantity_mad": 500000,
                "number_of_contracts": 5,
            },
            {
                "asset": "AFRIQUIA GAZ",
                "date": DATES[1],
                "market": "Central",
                "price": 505,
                "quantity": 800,
                "quantity_mad": 404000,
                "number_of_contracts": 4,
            },
            {
                "asset": "AFRIQUIA GAZ",
                "date": DATES[2],
                "market": "Central",
                "price": 508,
                "quantity": 900,
                "quantity_mad": 457200,
                "number_of_contracts": 6,
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "date": DATES[0],
                "market": "Central",
                "price": 120,
                "quantity": 2000,
                "quantity_mad": 240000,
                "number_of_contracts": 10,
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "date": DATES[1],
                "market": "Central",
                "price": 100,
                "quantity": 2500,
                "quantity_mad": 250000,
                "number_of_contracts": 12,
            },
            {
                "asset": "ATTIJARIWAFA BANK",
                "date": DATES[2],
                "market": "Central",
                "price": 105,
                "quantity": 2200,
                "quantity_mad": 231000,
                "number_of_contracts": 11,
            },
            {
                "asset": "AUTO HALL",
                "date": DATES[0],
                "market": "Central",
                "price": 200,
                "quantity": 500,
                "quantity_mad": 100000,
                "number_of_contracts": 3,
            },
            {
                "asset": "AUTO HALL",
                "date": DATES[1],
                "market": "Central",
                "price": 105,
                "quantity": 1200,
                "quantity_mad": 126000,
                "number_of_contracts": 6,
            },
            {
                "asset": "AUTO HALL",
                "date": DATES[2],
                "market": "Central",
                "price": 108,
                "quantity": 1100,
                "quantity_mad": 118800,
                "number_of_contracts": 5,
            },
            {
                "asset": "AUTO HALL",
                "date": DATES[2],
                "market": "Block",
                "price": 108,
                "quantity": 5000,
                "quantity_mad": 540000,
                "number_of_contracts": 1,
            },
        ]
    )

    df_index = pd.DataFrame(
        [
            {"asset": "MASI", "date": DATES[0], "close": 15000},
            {"asset": "MASI", "date": DATES[1], "close": 15100},
            {"asset": "MASI", "date": DATES[2], "close": 15200},
        ]
    )

    pp = ProcessMarket.__new__(ProcessMarket)
    pp.df_info = df_info
    pp.df_prices = df_prices
    pp.df_transactions = df_transactions
    pp.df_index = df_index
    return pp


def _closes(df, asset):
    return df.loc[df["asset"] == asset].sort_values("date")["close"].tolist()


def test_get_market_leaves_events_free_asset_unchanged(process_market):
    df = process_market.get_market()
    assert _closes(df, "AFRIQUIA GAZ") == [500.0, 505.0, 508.0]


def test_get_market_normalizes_bonus_share_price_drop(process_market):
    df = process_market.get_market()
    assert _closes(df, "ATTIJARIWAFA BANK") == [100.0, 100.0, 105.0]


def test_get_market_normalizes_stock_split(process_market):
    df = process_market.get_market()
    assert _closes(df, "AUTO HALL") == [100.0, 105.0, 108.0]


def test_get_market_scales_volume_for_split_adjusted_history(process_market):
    df = process_market.get_market()
    volumes = df.loc[df["asset"] == "AUTO HALL"].sort_values("date")["volume"].tolist()
    assert volumes == [1000, 1200, 1100]


def test_get_market_only_aggregates_central_market_volume(process_market):
    df = process_market.get_market()
    row = df.loc[(df["asset"] == "AUTO HALL") & (df["date"] == DATES[2])].iloc[0]
    assert row["volume"] == 1100
    assert row["mad"] == 118800


def test_get_market_computes_market_capitalization(process_market):
    df = process_market.get_market()
    row = df.loc[(df["asset"] == "AUTO HALL") & (df["date"] == DATES[0])].iloc[0]
    assert row["market_capitalization"] == 1_000_000 * 100.0


def test_get_market_dominance_metrics_sum_to_one_per_date(process_market):
    df = process_market.get_market()
    for date in DATES:
        day = df.loc[df["date"] == pd.to_datetime(date)]
        assert day["market_cap_dominance"].sum() == pytest.approx(1.0)
        assert day["volume_dominance"].sum() == pytest.approx(1.0)


def test_get_market_computes_spreads_and_pct_change(process_market):
    df = process_market.get_market()
    row = df.loc[(df["asset"] == "AFRIQUIA GAZ") & (df["date"] == DATES[1])].iloc[0]
    assert row["bid_offer_spread"] == pytest.approx(506 / 504 - 1)
    assert row["pct_change"] == pytest.approx(0.01)


def test_get_market_drops_par_value_and_number_of_shares_columns(process_market):
    df = process_market.get_market()
    assert "par_value" not in df.columns
    assert "number_of_shares" not in df.columns


def test_merge_info_forward_fills_close_for_suspended_trading(process_market):
    suspended_row = {
        "asset": "AFRIQUIA GAZ",
        "sector_abbreviation": "PEG",
        "date": "2025-01-16",
        "par_value": 100,
        "number_of_shares": 2_000_000,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
        "best_bid": 507,
        "best_offer": 509,
    }
    process_market.df_prices = pd.concat(
        [process_market.df_prices, pd.DataFrame([suspended_row])], ignore_index=True
    )

    process_market._merge_info()

    row = process_market.df_prices.loc[
        (process_market.df_prices["asset"] == "AFRIQUIA GAZ")
        & (process_market.df_prices["date"] == pd.to_datetime("2025-01-16"))
    ].iloc[0]
    assert row["close"] == 508.0
    assert row["open"] == 508.0
    assert row["high"] == 508.0
    assert row["low"] == 508.0


def test_get_market_keeps_suspended_asset_with_forward_filled_market_cap(
        process_market,
    ):
    suspended_row = {
        "asset": "AFRIQUIA GAZ",
        "sector_abbreviation": "PEG",
        "date": "2025-01-16",
        "par_value": 100,
        "number_of_shares": 2_000_000,
        "open": None,
        "high": None,
        "low": None,
        "close": None,
        "best_bid": 507,
        "best_offer": 509,
    }
    process_market.df_prices = pd.concat(
        [process_market.df_prices, pd.DataFrame([suspended_row])], ignore_index=True
    )

    df = process_market.get_market()

    row = df.loc[
        (df["asset"] == "AFRIQUIA GAZ") & (df["date"] == pd.to_datetime("2025-01-16"))
    ].iloc[0]
    assert row["close"] == 508.0
    assert row["market_capitalization"] == 2_000_000 * 508.0


def test_process_bonus_share_events_detects_and_backdates(process_market):
    process_market._merge_info()
    df = process_market._merge_prices_and_transactions()
    df, bonus_events = process_market._process_bonus_share_events(df)

    assert len(bonus_events) == 1
    event = bonus_events.iloc[0]
    assert event["asset"] == "ATTIJARIWAFA BANK"
    assert event["new_shares"] == 1_200_000

    backdated = df.loc[
        (df["asset"] == "ATTIJARIWAFA BANK") & (df["date"] == pd.to_datetime(DATES[1])),
        "number_of_shares",
    ].iloc[0]
    assert backdated == 1_200_000


def _order_row(df, asset, date, market="Central"):
    return df.loc[
        (df["asset"] == asset) & (df["date"] == pd.to_datetime(date)) & (df["market"] == market)
    ].iloc[0]


def test_get_orders_has_same_columns_as_fact_transactions(process_market):
    df_market = process_market.get_market()
    df_orders = process_market.get_orders(df_market)
    assert list(df_orders.columns) == [
        "asset",
        "price",
        "quantity",
        "quantity_mad",
        "number_of_contracts",
        "market",
        "date",
    ]


def test_get_orders_leaves_events_free_asset_unchanged(process_market):
    df_market = process_market.get_market()
    df_orders = process_market.get_orders(df_market)

    row = _order_row(df_orders, "AFRIQUIA GAZ", DATES[0])
    assert row["price"] == pytest.approx(500)
    assert row["quantity"] == pytest.approx(1000)
    assert row["quantity_mad"] == pytest.approx(500000)


def test_get_orders_normalizes_stock_split(process_market):
    df_market = process_market.get_market()
    df_orders = process_market.get_orders(df_market)

    before = _order_row(df_orders, "AUTO HALL", DATES[0])
    assert before["price"] == pytest.approx(100.0)
    assert before["quantity"] == pytest.approx(1000.0)

    after = _order_row(df_orders, "AUTO HALL", DATES[1])
    assert after["price"] == pytest.approx(105.0)
    assert after["quantity"] == pytest.approx(1200.0)


def test_get_orders_normalizes_bonus_share_price_drop(process_market):
    df_market = process_market.get_market()
    df_orders = process_market.get_orders(df_market)

    before = _order_row(df_orders, "ATTIJARIWAFA BANK", DATES[0])
    assert before["price"] == pytest.approx(100.0)
    assert before["quantity"] == pytest.approx(2400.0)

    after = _order_row(df_orders, "ATTIJARIWAFA BANK", DATES[1])
    assert after["price"] == pytest.approx(100.0)
    assert after["quantity"] == pytest.approx(2500.0)


def test_get_orders_leaves_quantity_mad_unadjusted(process_market):
    df_market = process_market.get_market()
    df_orders = process_market.get_orders(df_market)

    row = _order_row(df_orders, "ATTIJARIWAFA BANK", DATES[0])
    assert row["quantity_mad"] == pytest.approx(240000)


def test_get_orders_keeps_every_market_row(process_market):
    df_market = process_market.get_market()
    df_orders = process_market.get_orders(df_market)
    assert len(df_orders) == len(process_market.df_transactions)

    block_row = _order_row(df_orders, "AUTO HALL", DATES[2], market="Block")
    assert block_row["price"] == pytest.approx(108.0)
    assert block_row["quantity"] == pytest.approx(5000.0)


EXCHANGE_DATES = ["2026-12-11", "2026-12-15", "2026-12-16"]


@pytest.fixture
def exchange_market():
    rows = [
        (EXCHANGE_DATES[0], 2_838_000, 3650, 1100),
        (EXCHANGE_DATES[1], 2_064_000, 5020, 900),
        (EXCHANGE_DATES[2], 2_064_000, 5050, 700),
    ]
    pp = ProcessMarket.__new__(ProcessMarket)
    pp.df_info = pd.DataFrame(
        [
            {
                "asset": "LABEL VIE GROUPE",
                "symbol": "LBG",
                "sector": "Distributeurs",
                "sector_abbreviation": "DIS",
            }
        ]
    )
    pp.df_prices = pd.DataFrame(
        [
            {
                "asset": "LABEL VIE GROUPE",
                "sector_abbreviation": "DIS",
                "date": day,
                "par_value": 100,
                "number_of_shares": shares,
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "best_bid": close,
                "best_offer": close,
            }
            for day, shares, close, _ in rows
        ]
    )
    pp.df_transactions = pd.DataFrame(
        [
            {
                "asset": "LABEL VIE GROUPE",
                "date": day,
                "market": "Central",
                "price": close,
                "quantity": quantity,
                "quantity_mad": close * quantity,
                "number_of_contracts": 1,
            }
            for day, _, close, quantity in rows
        ]
    )
    pp.df_index = pd.DataFrame(columns=["asset", "date", "close"])
    return pp


def _corporate_events(pp):
    pp._merge_info()
    return pp._classify_corporate_events(pp._merge_prices_and_transactions())


def test_get_market_normalizes_share_exchange(exchange_market):
    df = exchange_market.get_market()
    assert _closes(df, "LABEL VIE GROUPE") == pytest.approx([3650 * 11 / 8, 5020, 5050])


def test_get_market_keeps_market_cap_and_scales_volume_before_share_exchange(
        exchange_market,
    ):
    df = exchange_market.get_market().sort_values("date")
    assert df["market_capitalization"].iloc[0] == pytest.approx(2_838_000 * 3650)
    assert df["volume"].iloc[0] == pytest.approx(1100 * 8 / 11)
    assert df["pct_change"].iloc[1] == pytest.approx(5020 / (3650 * 11 / 8) - 1)


def test_get_orders_normalizes_share_exchange(exchange_market):
    df_orders = exchange_market.get_orders(exchange_market.get_market())

    before = _order_row(df_orders, "LABEL VIE GROUPE", EXCHANGE_DATES[0])
    assert before["price"] == pytest.approx(3650 * 11 / 8)
    assert before["quantity"] == pytest.approx(800.0)

    after = _order_row(df_orders, "LABEL VIE GROUPE", EXCHANGE_DATES[1])
    assert after["price"] == pytest.approx(5020)
    assert after["quantity"] == pytest.approx(900)


def test_share_exchange_replaces_detected_capital_reduction(exchange_market):
    events = _corporate_events(exchange_market)
    on_exchange = events[events["date"] == pd.Timestamp(EXCHANGE_DATES[1])]

    assert len(on_exchange) == 1
    assert on_exchange["event_type"].iloc[0] == "share_exchange"
    assert on_exchange["split_ratio"].iloc[0] == pytest.approx(11 / 8)


def test_share_exchange_on_a_closed_day_applies_from_the_next_session(
        exchange_market, monkeypatch
    ):
    monkeypatch.setattr(
        "app.transform.process_market.SHARE_EXCHANGES",
        {"LABEL VIE GROUPE": ("2026-12-12", 11, 8)},
    )
    events = _corporate_events(exchange_market)
    exchange = events[events["event_type"] == "share_exchange"]
    assert exchange["date"].tolist() == [pd.Timestamp(EXCHANGE_DATES[1])]


def test_share_exchange_after_the_last_session_is_ignored(exchange_market, monkeypatch):
    monkeypatch.setattr(
        "app.transform.process_market.SHARE_EXCHANGES",
        {"LABEL VIE GROUPE": ("2027-01-04", 11, 8)},
    )
    df = exchange_market.get_market()
    assert _closes(df, "LABEL VIE GROUPE") == [3650.0, 5020.0, 5050.0]


def test_share_exchange_applies_when_no_share_count_changes(exchange_market):
    exchange_market.df_prices["number_of_shares"] = 2_064_000
    df = exchange_market.get_market()
    assert _closes(df, "LABEL VIE GROUPE") == pytest.approx([3650 * 11 / 8, 5020, 5050])


def _actions(pp):
    return pp.get_corporate_actions(pp.get_market())


def _action(actions, asset, event_type):
    rows = actions[(actions["asset"] == asset) & (actions["event_type"] == event_type)]
    assert len(rows) == 1
    return rows.iloc[0]


def test_get_corporate_actions_records_a_split(process_market):
    split = _action(_actions(process_market), "AUTO HALL", "split")

    assert split["date"] == pd.Timestamp(DATES[1])
    assert split["symbol"] == "ATH"
    assert split["previous_date"] == pd.Timestamp(DATES[0])
    assert (split["par_value_before"], split["par_value_after"]) == (100, 50)
    assert (split["shares_before"], split["shares_after"]) == (500_000, 1_000_000)
    assert (split["close_before"], split["close_after"]) == (200, 105)
    assert split["share_ratio"] == pytest.approx(2)
    assert split["price_factor"] == pytest.approx(0.5)
    assert "stock split" in split["description"]
    assert "multiplied by 0.5" in split["description"]


def test_get_corporate_actions_records_bonus_shares_instead_of_a_capital_increase(
        process_market,
    ):
    actions = _actions(process_market)
    bonus = _action(actions, "ATTIJARIWAFA BANK", "bonus_shares")

    assert bonus["date"] == pd.Timestamp(DATES[1])
    assert bonus["related_date"] == pd.Timestamp(DATES[2])
    assert (bonus["shares_before"], bonus["shares_after"]) == (1_000_000, 1_200_000)
    assert bonus["share_ratio"] == pytest.approx(1.2)
    assert bonus["price_factor"] == pytest.approx(1 / 1.2)
    assert "fell 16.67%" in bonus["description"]
    on_detachment = actions[
        (actions["asset"] == "ATTIJARIWAFA BANK") & (actions["date"] == pd.Timestamp(DATES[1]))
    ]
    assert on_detachment["event_type"].tolist() == ["bonus_shares"]


def test_get_corporate_actions_leaves_out_assets_without_events(process_market):
    actions = _actions(process_market)
    assert "AFRIQUIA GAZ" not in set(actions["asset"])
    assert list(actions.columns) == [
        "date",
        "asset",
        "symbol",
        "current_asset",
        "current_symbol",
        "event_type",
        "related_date",
        "previous_date",
        "par_value_before",
        "par_value_after",
        "shares_before",
        "shares_after",
        "close_before",
        "close_after",
        "share_ratio",
        "price_factor",
        "reverted",
        "description",
    ]


def test_get_corporate_actions_records_a_share_exchange(exchange_market):
    exchange = _action(_actions(exchange_market), "LABEL VIE GROUPE", "share_exchange")

    assert exchange["share_ratio"] == pytest.approx(8 / 11)
    assert exchange["price_factor"] == pytest.approx(11 / 8)
    assert "11 old shares became 8 new shares" in exchange["description"]


def _drop_rows(pp, asset, date):
    for name in ("df_prices", "df_transactions"):
        frame = getattr(pp, name)
        setattr(pp, name, frame[~((frame["asset"] == asset) & (frame["date"] == date))])


def test_get_corporate_actions_records_listings_and_delistings(process_market):
    _drop_rows(process_market, "AFRIQUIA GAZ", DATES[0])
    _drop_rows(process_market, "AUTO HALL", DATES[2])
    actions = _actions(process_market)

    listing = _action(actions, "AFRIQUIA GAZ", "listing")
    assert listing["date"] == pd.Timestamp(DATES[1])
    assert listing["shares_after"] == 2_000_000
    assert pd.isna(listing["shares_before"]) and pd.isna(listing["price_factor"])
    assert "first appears in the daily bulletins on 2025-01-14" in listing["description"]

    delisting = _action(actions, "AUTO HALL", "delisting")
    assert delisting["date"] == pd.Timestamp(DATES[1])
    assert delisting["related_date"] == pd.Timestamp(DATES[2])
    assert "from 2025-01-15 on leaves it out" in delisting["description"]


def test_get_market_adjusts_assets_that_left_before_the_last_session(process_market):
    _drop_rows(process_market, "AUTO HALL", DATES[2])
    df = process_market.get_market()
    assert _closes(df, "AUTO HALL") == [100.0, 105.0]


def test_get_corporate_actions_records_isin_changes_of_assets_in_the_data(process_market):
    actions = _actions(process_market)
    change = _action(actions, "ATTIJARIWAFA BANK", "isin_change")

    assert change["date"] == pd.Timestamp("2020-07-22")
    assert change["symbol"] == "ATW"
    assert pd.isna(change["close_after"]) and pd.isna(change["price_factor"])
    assert "from MA0000011926 to MA0000012445 on 2020-07-22" in change["description"]
    assert "name_change" not in set(actions["event_type"])


def test_get_corporate_actions_records_the_rename_with_the_ticker_change(exchange_market):
    rename = _action(_actions(exchange_market), "LABEL VIE GROUPE", "name_change")

    assert rename["date"] == pd.Timestamp("2026-12-15")
    assert "renamed from LABEL VIE (LBV) to LABEL VIE GROUPE (LBG)" in rename["description"]


def test_get_corporate_actions_uses_the_name_and_symbol_of_the_time(
        exchange_market, monkeypatch
    ):
    monkeypatch.setattr("app.transform.process_market.SHARE_EXCHANGES", {})
    old_dates = {day: f"2017-10-{6 + i:02d}" for i, day in enumerate(EXCHANGE_DATES)}
    for name in ("df_prices", "df_transactions"):
        getattr(exchange_market, name)["date"] = getattr(exchange_market, name)["date"].map(
            old_dates
        )
    reduction = _action(_actions(exchange_market), "LABEL VIE", "capital_reduction")

    assert reduction["symbol"] == "LBV"
    assert (reduction["current_asset"], reduction["current_symbol"]) == ("LABEL VIE GROUPE", "LBG")
    assert reduction["description"].startswith(
        "LABEL VIE (LBV), known today as LABEL VIE GROUPE (LBG), 2017-10-07: capital reduction."
    )


@pytest.mark.postgres
def test_save_corporate_actions_replaces_corporate_actions(process_market, pg_engine):
    process_market.engine = pg_engine
    actions = _actions(process_market)

    assert process_market.save_corporate_actions(actions) == len(actions)
    assert process_market.save_corporate_actions(actions) == len(actions)

    with pg_engine.connect() as conn:
        rows = conn.execute(
            select(CorporateAction.asset, CorporateAction.event_type, CorporateAction.related_date)
            .order_by(CorporateAction.asset)
        ).all()
    assert sorted(tuple(row) for row in rows) == [
        ("ATTIJARIWAFA BANK", "bonus_shares", dt.date.fromisoformat(DATES[2])),
        ("ATTIJARIWAFA BANK", "isin_change", None),
        ("AUTO HALL", "split", None),
    ]


@pytest.mark.postgres
def test_save_market_replaces_market_daily(process_market, pg_engine):
    process_market.engine = pg_engine
    df = process_market.get_market()

    assert process_market.save_market(df) == len(df)
    assert process_market.save_market(df) == len(df)

    with pg_engine.connect() as conn:
        assert count_rows(conn, MarketDaily) == len(df)
        dates = set(conn.execute(select(MarketDaily.date)).scalars())
    assert dates == {dt.date.fromisoformat(d) for d in DATES}


@pytest.mark.postgres
def test_save_orders_replaces_market_orders(process_market, pg_engine):
    process_market.engine = pg_engine
    df_orders = process_market.get_orders(process_market.get_market())

    assert process_market.save_orders(df_orders) == len(df_orders)
    assert process_market.save_orders(df_orders) == len(df_orders)

    with pg_engine.connect() as conn:
        assert count_rows(conn, MarketOrder) == len(df_orders)


@pytest.mark.postgres
def test_init_loads_assets_and_bulletin_tables(pg_engine):
    with pg_engine.begin() as conn:
        conn.execute(
            insert(Asset),
            [{"symbol": "GAZ", "asset": "AFRIQUIA GAZ", "type": "stock", "sector": "Petrole"}],
        )
        conn.execute(
            insert(BulletinPrice),
            [{"date": dt.date(2025, 1, 13), "asset": "AFRIQUIA GAZ", "close": 3500.0}],
        )
        conn.execute(
            insert(BulletinTransaction),
            [{"date": dt.date(2025, 1, 13), "asset": "AFRIQUIA GAZ", "price": 3500.0}],
        )

    processor = ProcessMarket(pg_engine)

    assert processor.df_info["symbol"].tolist() == ["GAZ"]
    assert len(processor.df_prices) == 1
    assert "id" not in processor.df_prices.columns
    assert len(processor.df_transactions) == 1
    assert processor.df_index.empty


@pytest.mark.postgres
def test_init_requires_assets(pg_engine):
    with pytest.raises(RuntimeError):
        ProcessMarket(pg_engine)
