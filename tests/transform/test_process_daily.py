import duckdb
import pandas as pd
import pytest

from src.transform.process_daily import ProcessPrices

DATES = ["2025-01-13", "2025-01-14", "2025-01-15"]


@pytest.fixture
def process_prices():
    df_info = pd.DataFrame(
        [
            {
                "Asset": "AFRIQUIA GAZ",
                "Symbol": "GAZ",
                "Sector": "Petrole",
                "Sector_Abbreviation": "PEG",
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Symbol": "ATW",
                "Sector": "Banques",
                "Sector_Abbreviation": "BAN",
            },
            {
                "Asset": "AUTO HALL",
                "Symbol": "ATH",
                "Sector": "Distributeurs",
                "Sector_Abbreviation": "DIS",
            },
        ]
    )

    df_prices = pd.DataFrame(
        [
            {
                "Asset": "AFRIQUIA GAZ",
                "Sector_Abbreviation": "PEG",
                "Date": DATES[0],
                "Par_Value": 100,
                "Number_of_Shares": 2_000_000,
                "Open": 500,
                "High": 505,
                "Low": 495,
                "Close": 500,
                "Best_Bid": 499,
                "Best_Offer": 501,
            },
            {
                "Asset": "AFRIQUIA GAZ",
                "Sector_Abbreviation": "PEG",
                "Date": DATES[1],
                "Par_Value": 100,
                "Number_of_Shares": 2_000_000,
                "Open": 500,
                "High": 510,
                "Low": 498,
                "Close": 505,
                "Best_Bid": 504,
                "Best_Offer": 506,
            },
            {
                "Asset": "AFRIQUIA GAZ",
                "Sector_Abbreviation": "PEG",
                "Date": DATES[2],
                "Par_Value": 100,
                "Number_of_Shares": 2_000_000,
                "Open": 505,
                "High": 512,
                "Low": 500,
                "Close": 508,
                "Best_Bid": 507,
                "Best_Offer": 509,
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Sector_Abbreviation": "BAN",
                "Date": DATES[0],
                "Par_Value": 100,
                "Number_of_Shares": 1_000_000,
                "Open": 118,
                "High": 121,
                "Low": 117,
                "Close": 120,
                "Best_Bid": 119,
                "Best_Offer": 121,
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Sector_Abbreviation": "BAN",
                "Date": DATES[1],
                "Par_Value": 100,
                "Number_of_Shares": 1_000_000,
                "Open": 100,
                "High": 102,
                "Low": 99,
                "Close": 100,
                "Best_Bid": 99,
                "Best_Offer": 101,
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Sector_Abbreviation": "BAN",
                "Date": DATES[2],
                "Par_Value": 100,
                "Number_of_Shares": 1_200_000,
                "Open": 104,
                "High": 106,
                "Low": 103,
                "Close": 105,
                "Best_Bid": 104,
                "Best_Offer": 106,
            },
            {
                "Asset": "AUTO HALL",
                "Sector_Abbreviation": "DIS",
                "Date": DATES[0],
                "Par_Value": 100,
                "Number_of_Shares": 500_000,
                "Open": 198,
                "High": 202,
                "Low": 197,
                "Close": 200,
                "Best_Bid": 199,
                "Best_Offer": 201,
            },
            {
                "Asset": "AUTO HALL",
                "Sector_Abbreviation": "DIS",
                "Date": DATES[1],
                "Par_Value": 50,
                "Number_of_Shares": 1_000_000,
                "Open": 103,
                "High": 106,
                "Low": 102,
                "Close": 105,
                "Best_Bid": 104,
                "Best_Offer": 106,
            },
            {
                "Asset": "AUTO HALL",
                "Sector_Abbreviation": "DIS",
                "Date": DATES[2],
                "Par_Value": 50,
                "Number_of_Shares": 1_000_000,
                "Open": 105,
                "High": 109,
                "Low": 104,
                "Close": 108,
                "Best_Bid": 107,
                "Best_Offer": 109,
            },
        ]
    )

    df_transactions = pd.DataFrame(
        [
            {
                "Asset": "AFRIQUIA GAZ",
                "Date": DATES[0],
                "Market": "Central",
                "Quantity": 1000,
                "Quantity_MAD": 500000,
                "Number_of_Contracts": 5,
            },
            {
                "Asset": "AFRIQUIA GAZ",
                "Date": DATES[1],
                "Market": "Central",
                "Quantity": 800,
                "Quantity_MAD": 404000,
                "Number_of_Contracts": 4,
            },
            {
                "Asset": "AFRIQUIA GAZ",
                "Date": DATES[2],
                "Market": "Central",
                "Quantity": 900,
                "Quantity_MAD": 457200,
                "Number_of_Contracts": 6,
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Date": DATES[0],
                "Market": "Central",
                "Quantity": 2000,
                "Quantity_MAD": 240000,
                "Number_of_Contracts": 10,
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Date": DATES[1],
                "Market": "Central",
                "Quantity": 2500,
                "Quantity_MAD": 250000,
                "Number_of_Contracts": 12,
            },
            {
                "Asset": "ATTIJARIWAFA BANK",
                "Date": DATES[2],
                "Market": "Central",
                "Quantity": 2200,
                "Quantity_MAD": 231000,
                "Number_of_Contracts": 11,
            },
            {
                "Asset": "AUTO HALL",
                "Date": DATES[0],
                "Market": "Central",
                "Quantity": 500,
                "Quantity_MAD": 100000,
                "Number_of_Contracts": 3,
            },
            {
                "Asset": "AUTO HALL",
                "Date": DATES[1],
                "Market": "Central",
                "Quantity": 1200,
                "Quantity_MAD": 126000,
                "Number_of_Contracts": 6,
            },
            {
                "Asset": "AUTO HALL",
                "Date": DATES[2],
                "Market": "Central",
                "Quantity": 1100,
                "Quantity_MAD": 118800,
                "Number_of_Contracts": 5,
            },
            {
                "Asset": "AUTO HALL",
                "Date": DATES[2],
                "Market": "Block",
                "Quantity": 5000,
                "Quantity_MAD": 540000,
                "Number_of_Contracts": 1,
            },
        ]
    )

    df_index = pd.DataFrame(
        [
            {"Asset": "MASI", "Date": DATES[0], "Close": 15000},
            {"Asset": "MASI", "Date": DATES[1], "Close": 15100},
            {"Asset": "MASI", "Date": DATES[2], "Close": 15200},
        ]
    )

    pp = ProcessPrices.__new__(ProcessPrices)
    pp.df_info = df_info
    pp.df_prices = df_prices
    pp.df_transactions = df_transactions
    pp.df_index = df_index
    return pp


def _closes(df, asset):
    return df.loc[df["Asset"] == asset].sort_values("Date")["Close"].tolist()


def test_get_ohlcv_leaves_events_free_asset_unchanged(process_prices):
    df = process_prices.get_ohlcv()
    assert _closes(df, "AFRIQUIA GAZ") == [500.0, 505.0, 508.0]


def test_get_ohlcv_normalizes_bonus_share_price_drop(process_prices):
    df = process_prices.get_ohlcv()
    assert _closes(df, "ATTIJARIWAFA BANK") == [100.0, 100.0, 105.0]


def test_get_ohlcv_normalizes_stock_split(process_prices):
    df = process_prices.get_ohlcv()
    assert _closes(df, "AUTO HALL") == [100.0, 105.0, 108.0]


def test_get_ohlcv_scales_volume_for_split_adjusted_history(process_prices):
    df = process_prices.get_ohlcv()
    volumes = df.loc[df["Asset"] == "AUTO HALL"].sort_values("Date")["Volume"].tolist()
    assert volumes == [1000, 1200, 1100]


def test_get_ohlcv_only_aggregates_central_market_volume(process_prices):
    df = process_prices.get_ohlcv()
    row = df.loc[(df["Asset"] == "AUTO HALL") & (df["Date"] == DATES[2])].iloc[0]
    assert row["Volume"] == 1100
    assert row["MAD"] == 118800


def test_get_ohlcv_computes_market_capitalization(process_prices):
    df = process_prices.get_ohlcv()
    row = df.loc[(df["Asset"] == "AUTO HALL") & (df["Date"] == DATES[0])].iloc[0]
    assert row["Market_Capitalization"] == 1_000_000 * 100.0


def test_get_ohlcv_dominance_metrics_sum_to_one_per_date(process_prices):
    df = process_prices.get_ohlcv()
    for date in DATES:
        day = df.loc[df["Date"] == pd.to_datetime(date)]
        assert day["Market_Cap_Dominance"].sum() == pytest.approx(1.0)
        assert day["Volume_Dominance"].sum() == pytest.approx(1.0)


def test_get_ohlcv_computes_spreads_and_pct_change(process_prices):
    df = process_prices.get_ohlcv()
    row = df.loc[(df["Asset"] == "AFRIQUIA GAZ") & (df["Date"] == DATES[1])].iloc[0]
    assert row["Bid_Offer_Spread"] == pytest.approx(506 / 504 - 1)
    assert row["Pct_Change"] == pytest.approx(0.01)


def test_get_ohlcv_drops_par_value_and_number_of_shares_columns(process_prices):
    df = process_prices.get_ohlcv()
    assert "Par_Value" not in df.columns
    assert "Number_of_Shares" not in df.columns


def test_process_bonus_share_events_detects_and_backdates(process_prices):
    process_prices._merge_info()
    df = process_prices._merge_prices_and_transactions()
    df, bonus_events = process_prices._process_bonus_share_events(df)

    assert len(bonus_events) == 1
    event = bonus_events.iloc[0]
    assert event["Asset"] == "ATTIJARIWAFA BANK"
    assert event["New_Shares"] == 1_200_000

    backdated = df.loc[
        (df["Asset"] == "ATTIJARIWAFA BANK") & (df["Date"] == pd.to_datetime(DATES[1])),
        "Number_of_Shares",
    ].iloc[0]
    assert backdated == 1_200_000


def test_save_ohlcv_writes_fact_ohlcv_to_cse_ready(
        process_prices, s3_client, warehouse_path
    ):
    df = process_prices.get_ohlcv()
    process_prices.save_ohlcv(df)

    obj = s3_client.get_object(Bucket="cse-ready", Key="cse_prices.duckdb")
    assert obj["ContentLength"] > 0

    con = duckdb.connect(str(warehouse_path / "cse_prices.duckdb"), read_only=True)
    count = con.execute("SELECT COUNT(*) FROM fact_ohlcv").fetchone()[0]
    con.close()
    assert count == len(df)
