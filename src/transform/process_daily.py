import io
import logging

import duckdb
import pandas as pd
from botocore.exceptions import ClientError

from src.constants import BUCKET_EXTRACTED, BUCKET_READY, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

DAILY_BULLETINS_WAREHOUSE_NAME = "daily_bulletins"
PRICES_WAREHOUSE_NAME = "cse_prices"
FACT_ASSET_OHLC = "fact_asset_ohlc"
FACT_ASSET_TRANSACTIONS = "fact_asset_transactions"
FACT_INDEX_CLOSE = "fact_index_close"
FACT_OHLCV = "fact_ohlcv"

logger = logging.getLogger(__name__)

SPLIT_TOLERANCE = 0.10
MATERIAL_SHARES_THRESHOLD = 0.15

BONUS_SHARE_DROP_THRESHOLD = -0.10
BONUS_SHARE_SEARCH_WINDOW = 60
BONUS_SHARE_RATIO_TOLERANCE = 0.10


class ProcessPrices:
    def __init__(self) -> None:
        client = get_client()
        self.df_info = self._load_info_csv(client)

        pull_warehouse(client, DAILY_BULLETINS_WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(
                ROOT_PATH
                / "data"
                / "warehouse"
                / f"{DAILY_BULLETINS_WAREHOUSE_NAME}.duckdb"
            ),
            read_only=True,
        )
        try:
            self.df_prices = self.get_tables(con, FACT_ASSET_OHLC)
            self.df_transactions = self.get_tables(con, FACT_ASSET_TRANSACTIONS)
            self.df_index = self.get_tables(con, FACT_INDEX_CLOSE)
        finally:
            con.close()

    @staticmethod
    def _load_info_csv(client) -> pd.DataFrame:
        try:
            info_bytes = client.get_object(Bucket=BUCKET_READY, Key="info.csv")[
                "Body"
            ].read()
        except ClientError as e:
            error_code = e.response.get("Error", {}).get("Code", "")
            if error_code in ("404", "NoSuchKey", "NotFound"):
                raise RuntimeError(
                    f"{BUCKET_READY}/info.csv not found. Run `python -m src.storage.migrate_raw` "
                    "first to upload it."
                ) from e
            raise
        return pd.read_csv(io.BytesIO(info_bytes))

    def get_tables(self, con, table: str) -> pd.DataFrame:
        return con.execute(f"SELECT * FROM {table}").df()

    # ---------- loading / merging ----------

    def _merge_info(self) -> None:
        self.df_prices["Date"] = pd.to_datetime(self.df_prices["Date"])
        self.df_transactions["Date"] = pd.to_datetime(self.df_transactions["Date"])

        self.df_prices = self.df_prices.merge(
            self.df_info[["Asset", "Symbol", "Sector"]], on="Asset", how="left"
        ).dropna(subset=["Close"])

        self.df_transactions = self.df_transactions.merge(
            self.df_info[["Asset", "Symbol", "Sector", "Sector_Abbreviation"]],
            on="Asset",
            how="left",
        ).dropna(subset=["Quantity"])

    def _aggregate_transactions(self) -> pd.DataFrame:
        central = self.df_transactions[self.df_transactions["Market"] == "Central"]
        return (
            central.groupby(["Asset", "Date"])
            .agg(
                {
                    "Quantity": "sum",
                    "Quantity_MAD": "sum",
                    "Number_of_Contracts": "sum",
                    "Asset": "count",
                }
            )
            .rename(
                columns={
                    "Quantity": "Volume",
                    "Quantity_MAD": "MAD",
                    "Number_of_Contracts": "Transactions",
                    "Asset": "Price_Discoveries",
                }
            )
            .reset_index()
        )

    def _merge_prices_and_transactions(self) -> pd.DataFrame:
        df_transactions_agg = self._aggregate_transactions()
        df = self.df_prices.merge(df_transactions_agg, on=["Asset", "Date"], how="left")

        df["Volume"] = df["Volume"].fillna(0).astype(int)
        df["MAD"] = df["MAD"].fillna(0).astype(int)
        df["Transactions"] = df["Transactions"].fillna(0).astype(int)
        df["Price_Discoveries"] = df["Price_Discoveries"].fillna(0).astype(int)
        df["Date"] = pd.to_datetime(df["Date"])

        return df[
            [
                "Asset",
                "Symbol",
                "Sector",
                "Sector_Abbreviation",
                "Date",
                "Par_Value",
                "Number_of_Shares",
                "Open",
                "High",
                "Low",
                "Close",
                "Volume",
                "Best_Bid",
                "Best_Offer",
                "MAD",
                "Transactions",
                "Price_Discoveries",
            ]
        ].sort_values("Date", ignore_index=True)

    # ---------- bonus share detection & backdating ----------

    def _detect_bonus_share_events(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.sort_values(["Asset", "Date"]).reset_index(drop=True)
        changes = (
            df.groupby("Asset")[["Par_Value", "Close", "Number_of_Shares"]]
            .pct_change()
            .fillna(0)
        )
        changes.columns = ["Par_Value_pct", "Close_pct", "Number_of_Shares_pct"]
        changes = pd.concat([df[["Asset", "Date"]], changes], axis=1)

        candidates = changes[
            (changes["Close_pct"] < BONUS_SHARE_DROP_THRESHOLD)
            & (changes["Par_Value_pct"] == 0)
            & (changes["Number_of_Shares_pct"] == 0)
        ]

        results = []
        for _, row in candidates.iterrows():
            asset_df = df[df["Asset"] == row["Asset"]].reset_index(drop=True)
            idx_match = asset_df.index[asset_df["Date"] == row["Date"]]
            if len(idx_match) == 0:
                continue
            idx = idx_match[0]

            implied_share_ratio = 1 / (1 + row["Close_pct"])
            base_shares = asset_df.loc[idx, "Number_of_Shares"]
            if base_shares == 0:
                continue

            window = asset_df.loc[idx + 1 : idx + BONUS_SHARE_SEARCH_WINDOW]
            for _, wrow in window.iterrows():
                actual_ratio = wrow["Number_of_Shares"] / base_shares
                if (
                    abs(actual_ratio - implied_share_ratio) / implied_share_ratio
                    < BONUS_SHARE_RATIO_TOLERANCE
                ):
                    results.append(
                        {
                            "Asset": row["Asset"],
                            "Detachment_Date": row["Date"],
                            "Share_Update_Date": wrow["Date"],
                            "Close_pct": row["Close_pct"],
                            "Implied_Ratio": implied_share_ratio,
                            "Actual_Ratio": actual_ratio,
                            "New_Shares": wrow["Number_of_Shares"],
                        }
                    )
                    break

        return pd.DataFrame(results)

    def _backdate_bonus_share_counts(
        self, df: pd.DataFrame, bonus_events: pd.DataFrame
    ) -> pd.DataFrame:
        if bonus_events.empty:
            return df

        df = df.copy()
        for _, ev in bonus_events.iterrows():
            mask = (
                (df["Asset"] == ev["Asset"])
                & (df["Date"] >= ev["Detachment_Date"])
                & (df["Date"] < ev["Share_Update_Date"])
            )
            df.loc[mask, "Number_of_Shares"] = ev["New_Shares"]
        return df

    def _process_bonus_share_events(
        self, df: pd.DataFrame
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        bonus_events = self._detect_bonus_share_events(df)
        df = self._backdate_bonus_share_counts(df, bonus_events)
        return df, bonus_events

    # ---------- corporate event detection & classification ----------

    def _detect_corporate_events(self, df: pd.DataFrame) -> pd.DataFrame:
        changes = (
            df.sort_values(["Asset", "Date"])
            .groupby("Asset")[["Par_Value", "Close", "Number_of_Shares"]]
            .pct_change()
            .fillna(0)
        )
        changes.columns = ["Par_Value_pct", "Close_pct", "Number_of_Shares_pct"]

        events = pd.concat([df[["Asset", "Date"]], changes], axis=1)
        return events[
            (events["Par_Value_pct"] != 0) | (events["Number_of_Shares_pct"] != 0)
        ].copy()

    @staticmethod
    def _classify_event(
        par_pct: float,
        close_pct: float,
        shares_pct: float,
        tol: float = SPLIT_TOLERANCE,
    ) -> tuple[str, float]:
        par_ratio = 1 + par_pct
        shares_ratio = 1 + shares_pct
        capital_ratio = par_ratio * shares_ratio

        if abs(capital_ratio - 1) <= tol and abs(shares_ratio - 1) > tol:
            return "split", par_ratio
        if abs(shares_ratio - 1) <= tol:
            return "no_price_effect", 1.0
        if capital_ratio > 1 + tol and shares_ratio > 1 + tol:
            return "capital_increase", None
        if capital_ratio < 1 - tol:
            return "capital_reduction", 1.0
        return "review", None

    def _flag_transient_share_changes(
        self,
        df: pd.DataFrame,
        events: pd.DataFrame,
        window: int = 5,
        min_move: float = 0.02,
    ) -> pd.DataFrame:
        if events.empty:
            return events.assign(
                Persists=pd.Series(dtype=bool), Reverted=pd.Series(dtype=bool)
            )

        df = df.sort_values(["Asset", "Date"])
        checks = []
        for _, row in events.iterrows():
            if abs(row["Number_of_Shares_pct"]) < min_move:
                checks.append({**row.to_dict(), "Persists": True, "Reverted": False})
                continue

            asset_df = df[df["Asset"] == row["Asset"]].reset_index(drop=True)
            idx_match = asset_df.index[asset_df["Date"] == row["Date"]]
            if len(idx_match) == 0:
                continue
            idx = idx_match[0]
            before = asset_df.loc[max(idx - 1, 0), "Number_of_Shares"]
            after = asset_df.loc[idx, "Number_of_Shares"]
            later_idx = min(idx + window, len(asset_df) - 1)
            later = asset_df.loc[later_idx, "Number_of_Shares"]

            move = after - before
            reverted = move != 0 and abs(later - before) < 0.25 * abs(move)
            persists = move != 0 and abs(later - after) < 0.05 * abs(move)

            checks.append({**row.to_dict(), "Persists": persists, "Reverted": reverted})

        return pd.DataFrame(checks)

    def _classify_corporate_events(self, df: pd.DataFrame) -> pd.DataFrame:
        events = self._detect_corporate_events(df)
        if events.empty:
            return events

        classified = events.apply(
            lambda row: self._classify_event(
                row["Par_Value_pct"], row["Close_pct"], row["Number_of_Shares_pct"]
            ),
            axis=1,
            result_type="expand",
        )
        classified.columns = ["Event_Type", "Split_Ratio"]
        events = pd.concat([events, classified], axis=1)

        events = self._flag_transient_share_changes(df, events)
        return events

    # ---------- normalization ----------

    def _build_split_adjusted_par_value(
        self, df: pd.DataFrame, events: pd.DataFrame
    ) -> pd.DataFrame:
        df = df.sort_values(["Asset", "Date"]).copy()
        splits = events.loc[
            events["Event_Type"] == "split", ["Asset", "Date", "Split_Ratio"]
        ]

        df = df.merge(splits, on=["Asset", "Date"], how="left")
        df["Split_Ratio"] = df["Split_Ratio"].fillna(1.0)
        df["Split_Factor"] = df.groupby("Asset")["Split_Ratio"].cumprod()

        initial_par = df.groupby("Asset")["Par_Value"].transform("first")
        df["Adjusted_Par_Value"] = initial_par * df["Split_Factor"]
        return df.drop(columns=["Split_Ratio", "Split_Factor"])

    def _normalize_by_par_value(self, df: pd.DataFrame) -> pd.DataFrame:
        events = self._classify_corporate_events(df)
        changed_assets = events["Asset"].unique() if not events.empty else []

        df_changed = df[df["Asset"].isin(changed_assets)].copy()
        df_unchanged = df[~df["Asset"].isin(changed_assets)].copy()

        if not df_changed.empty:
            df_changed = self._build_split_adjusted_par_value(df_changed, events)

            latest_date = df["Date"].max()
            current_par_value = df_changed.loc[
                df_changed["Date"] == latest_date, ["Asset", "Adjusted_Par_Value"]
            ].rename(columns={"Adjusted_Par_Value": "Current_Par_Value"})
            df_changed = df_changed.merge(current_par_value, on="Asset", how="left")

            for col in ["Open", "High", "Low", "Close", "Best_Bid", "Best_Offer"]:
                df_changed[col] = (
                    df_changed[col]
                    / df_changed["Adjusted_Par_Value"]
                    * df_changed["Current_Par_Value"]
                )
            df_changed["Volume"] = (
                df_changed["Volume"]
                * df_changed["Adjusted_Par_Value"]
                / df_changed["Current_Par_Value"]
            )
            df_changed["Number_of_Shares"] = (
                df_changed["Number_of_Shares"]
                * df_changed["Adjusted_Par_Value"]
                / df_changed["Current_Par_Value"]
            )
            df_changed = df_changed.drop(
                columns=["Adjusted_Par_Value", "Current_Par_Value"]
            )

        df = pd.concat([df_changed, df_unchanged], ignore_index=True)
        return df.drop(columns=["Par_Value"])

    def _normalize_by_number_of_shares(
        self, df: pd.DataFrame, bonus_events: pd.DataFrame
    ) -> pd.DataFrame:
        bonus_assets = (
            list(bonus_events["Asset"].unique()) if not bonus_events.empty else []
        )
        if not bonus_assets:
            return df.drop(columns=["Number_of_Shares"])

        df = df.sort_values(["Asset", "Date"]).copy()
        latest_date = df["Date"].max()
        current_shares = df.loc[
            df["Date"] == latest_date, ["Asset", "Number_of_Shares"]
        ].rename(columns={"Number_of_Shares": "Current_Number_of_Shares"})
        df = df.merge(current_shares, on="Asset", how="left")

        for col in ["Open", "High", "Low", "Close", "Best_Bid", "Best_Offer"]:
            df.loc[df["Asset"].isin(bonus_assets), col] = (
                df.loc[df["Asset"].isin(bonus_assets), col]
                * df.loc[df["Asset"].isin(bonus_assets), "Number_of_Shares"]
                / df.loc[df["Asset"].isin(bonus_assets), "Current_Number_of_Shares"]
            )

        return df.drop(columns=["Number_of_Shares", "Current_Number_of_Shares"])

    # ---------- derived metrics ----------

    def _compute_market_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        df["Market_Capitalization"] = df["Number_of_Shares"] * df["Close"]
        df["Turnover_Ratio"] = df["MAD"] / df["Market_Capitalization"]
        return df

    def _compute_dominance_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.merge(
            df.groupby("Date", as_index=False)["Market_Capitalization"]
            .sum()
            .rename(columns={"Market_Capitalization": "Total_Market_Cap"}),
            on="Date",
            how="left",
        )
        df["Market_Cap_Dominance"] = (
            df["Market_Capitalization"] / df["Total_Market_Cap"]
        )

        df = df.merge(
            df.groupby("Date", as_index=False)["MAD"]
            .sum()
            .rename(columns={"MAD": "Total_MAD"}),
            on="Date",
            how="left",
        )
        df["Volume_Dominance"] = df["MAD"] / df["Total_MAD"]
        return df.drop(columns=["Total_Market_Cap", "Total_MAD"])

    def _compute_spread_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        df["Bid_Offer_Spread"] = (df["Best_Offer"] / df["Best_Bid"]) - 1
        df["Close_Offer_Spread"] = (df["Best_Offer"] / df["Close"]) - 1
        df["Close_Bid_Spread"] = (df["Best_Bid"] / df["Close"]) - 1
        df["Pct_Change"] = df.groupby("Asset")["Close"].pct_change().fillna(0)
        return df

    # ---------- orchestration ----------

    def get_ohlcv(self) -> pd.DataFrame:
        self._merge_info()
        df = self._merge_prices_and_transactions()
        df, bonus_events = self._process_bonus_share_events(df)
        df = self._normalize_by_par_value(df)
        df = self._compute_market_metrics(df)
        df = self._compute_dominance_metrics(df)
        df = self._normalize_by_number_of_shares(df, bonus_events)
        df = self._compute_spread_metrics(df)
        return df.sort_values(["Date", "Asset"], ignore_index=True)

    # ---------- persistence ----------

    def save_ohlcv(self, df: pd.DataFrame) -> None:
        client = get_client()
        pull_warehouse(client, PRICES_WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{PRICES_WAREHOUSE_NAME}.duckdb")
        )
        try:
            con.execute(f"CREATE OR REPLACE TABLE {FACT_OHLCV} AS SELECT * FROM df")
        finally:
            con.close()
        push_warehouse(client, PRICES_WAREHOUSE_NAME, BUCKET_READY)


def main() -> None:
    setup_logging("process_daily")
    processor = ProcessPrices()
    df = processor.get_ohlcv()
    processor.save_ohlcv(df)


if __name__ == "__main__":
    main()
