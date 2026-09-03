import io
import logging

import duckdb
import pandas as pd
from botocore.exceptions import ClientError

from src.constants import BUCKET_EXTRACTED, BUCKET_READY, ROOT_PATH
from src.logging_config import setup_logging
from src.storage.client import get_client
from src.storage.warehouse import pull_warehouse, push_warehouse

REPORTS_WAREHOUSE_NAME = "reports"
MARKET_WAREHOUSE_NAME = "market"
FACT_PRICES = "fact_prices"
FACT_TRANSACTIONS = "fact_transactions"
FACT_INDEX = "fact_index"
FACT_MARKET = "fact_market"
FACT_ORDERS = "fact_orders"

logger = logging.getLogger(__name__)

SPLIT_TOLERANCE = 0.10
MATERIAL_SHARES_THRESHOLD = 0.15

BONUS_SHARE_DROP_THRESHOLD = -0.10
BONUS_SHARE_SEARCH_WINDOW = 60
BONUS_SHARE_RATIO_TOLERANCE = 0.10


class ProcessMarket:
    def __init__(self) -> None:
        client = get_client()
        self.df_info = self._load_info_csv(client)

        pull_warehouse(client, REPORTS_WAREHOUSE_NAME, BUCKET_EXTRACTED)
        con = duckdb.connect(
            str(
                ROOT_PATH
                / "data"
                / "warehouse"
                / f"{REPORTS_WAREHOUSE_NAME}.duckdb"
            ),
            read_only=True,
        )
        try:
            self.df_prices = self.get_tables(con, FACT_PRICES)
            self.df_transactions = self.get_tables(con, FACT_TRANSACTIONS)
            self.df_index = self.get_tables(con, FACT_INDEX)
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

    def _merge_info(self) -> None:
        self.df_prices["date"] = pd.to_datetime(self.df_prices["date"])
        self.df_transactions["date"] = pd.to_datetime(self.df_transactions["date"])

        self.df_prices = self.df_prices.merge(
            self.df_info[["asset", "symbol", "sector"]], on="asset", how="left"
        ).sort_values(["asset", "date"])
        self.df_prices["close"] = self.df_prices.groupby("asset")["close"].ffill()
        for col in ("open", "high", "low"):
            self.df_prices[col] = self.df_prices[col].fillna(self.df_prices["close"])
        self.df_prices = self.df_prices.dropna(subset=["close"])

        self.df_transactions = self.df_transactions.merge(
            self.df_info[["asset", "symbol", "sector", "sector_abbreviation"]],
            on="asset",
            how="left",
        ).dropna(subset=["quantity"])

    def _aggregate_transactions(self) -> pd.DataFrame:
        central = self.df_transactions[self.df_transactions["market"] == "Central"]
        return (
            central.groupby(["asset", "date"])
            .agg(
                {
                    "quantity": "sum",
                    "quantity_mad": "sum",
                    "number_of_contracts": "sum",
                    "asset": "count",
                }
            )
            .rename(
                columns={
                    "quantity": "volume",
                    "quantity_mad": "mad",
                    "number_of_contracts": "transactions",
                    "asset": "price_discoveries",
                }
            )
            .reset_index()
        )

    def _merge_prices_and_transactions(self) -> pd.DataFrame:
        df_transactions_agg = self._aggregate_transactions()
        df = self.df_prices.merge(df_transactions_agg, on=["asset", "date"], how="left")

        df["volume"] = df["volume"].fillna(0).astype(int)
        df["mad"] = df["mad"].fillna(0).astype(int)
        df["transactions"] = df["transactions"].fillna(0).astype(int)
        df["price_discoveries"] = df["price_discoveries"].fillna(0).astype(int)
        df["date"] = pd.to_datetime(df["date"])

        return df[
            [
                "asset",
                "symbol",
                "sector",
                "sector_abbreviation",
                "date",
                "par_value",
                "number_of_shares",
                "open",
                "high",
                "low",
                "close",
                "volume",
                "best_bid",
                "best_offer",
                "mad",
                "transactions",
                "price_discoveries",
            ]
        ].sort_values("date", ignore_index=True)

    def _detect_bonus_share_events(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.sort_values(["asset", "date"]).reset_index(drop=True)
        changes = (
            df.groupby("asset")[["par_value", "close", "number_of_shares"]]
            .pct_change()
            .fillna(0)
        )
        changes.columns = ["par_value_pct", "close_pct", "number_of_shares_pct"]
        changes = pd.concat([df[["asset", "date"]], changes], axis=1)

        candidates = changes[
            (changes["close_pct"] < BONUS_SHARE_DROP_THRESHOLD)
            & (changes["par_value_pct"] == 0)
            & (changes["number_of_shares_pct"] == 0)
        ]

        results = []
        for _, row in candidates.iterrows():
            asset_df = df[df["asset"] == row["asset"]].reset_index(drop=True)
            idx_match = asset_df.index[asset_df["date"] == row["date"]]
            if len(idx_match) == 0:
                continue
            idx = idx_match[0]

            implied_share_ratio = 1 / (1 + row["close_pct"])
            base_shares = asset_df.loc[idx, "number_of_shares"]
            if base_shares == 0:
                continue

            window = asset_df.loc[idx + 1 : idx + BONUS_SHARE_SEARCH_WINDOW]
            for _, wrow in window.iterrows():
                actual_ratio = wrow["number_of_shares"] / base_shares
                if (
                    abs(actual_ratio - implied_share_ratio) / implied_share_ratio
                    < BONUS_SHARE_RATIO_TOLERANCE
                ):
                    results.append(
                        {
                            "asset": row["asset"],
                            "detachment_date": row["date"],
                            "share_update_date": wrow["date"],
                            "close_pct": row["close_pct"],
                            "implied_ratio": implied_share_ratio,
                            "actual_ratio": actual_ratio,
                            "new_shares": wrow["number_of_shares"],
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
                (df["asset"] == ev["asset"])
                & (df["date"] >= ev["detachment_date"])
                & (df["date"] < ev["share_update_date"])
            )
            df.loc[mask, "number_of_shares"] = ev["new_shares"]
        return df

    def _process_bonus_share_events(
            self, df: pd.DataFrame
        ) -> tuple[pd.DataFrame, pd.DataFrame]:
        bonus_events = self._detect_bonus_share_events(df)
        df = self._backdate_bonus_share_counts(df, bonus_events)
        return df, bonus_events

    def _detect_corporate_events(self, df: pd.DataFrame) -> pd.DataFrame:
        changes = (
            df.sort_values(["asset", "date"])
            .groupby("asset")[["par_value", "close", "number_of_shares"]]
            .pct_change()
            .fillna(0)
        )
        changes.columns = ["par_value_pct", "close_pct", "number_of_shares_pct"]

        events = pd.concat([df[["asset", "date"]], changes], axis=1)
        return events[
            (events["par_value_pct"] != 0) | (events["number_of_shares_pct"] != 0)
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
                persists=pd.Series(dtype=bool), reverted=pd.Series(dtype=bool)
            )

        df = df.sort_values(["asset", "date"])
        checks = []
        for _, row in events.iterrows():
            if abs(row["number_of_shares_pct"]) < min_move:
                checks.append({**row.to_dict(), "persists": True, "reverted": False})
                continue

            asset_df = df[df["asset"] == row["asset"]].reset_index(drop=True)
            idx_match = asset_df.index[asset_df["date"] == row["date"]]
            if len(idx_match) == 0:
                continue
            idx = idx_match[0]
            before = asset_df.loc[max(idx - 1, 0), "number_of_shares"]
            after = asset_df.loc[idx, "number_of_shares"]
            later_idx = min(idx + window, len(asset_df) - 1)
            later = asset_df.loc[later_idx, "number_of_shares"]

            move = after - before
            reverted = move != 0 and abs(later - before) < 0.25 * abs(move)
            persists = move != 0 and abs(later - after) < 0.05 * abs(move)

            checks.append({**row.to_dict(), "persists": persists, "reverted": reverted})

        return pd.DataFrame(checks)

    def _classify_corporate_events(self, df: pd.DataFrame) -> pd.DataFrame:
        events = self._detect_corporate_events(df)
        if events.empty:
            return events

        classified = events.apply(
            lambda row: self._classify_event(
                row["par_value_pct"], row["close_pct"], row["number_of_shares_pct"]
            ),
            axis=1,
            result_type="expand",
        )
        classified.columns = ["event_type", "split_ratio"]
        events = pd.concat([events, classified], axis=1)

        events = self._flag_transient_share_changes(df, events)
        return events

    def _build_split_adjusted_par_value(
            self, df: pd.DataFrame, events: pd.DataFrame
        ) -> pd.DataFrame:
        df = df.sort_values(["asset", "date"]).copy()
        splits = events.loc[
            events["event_type"] == "split", ["asset", "date", "split_ratio"]
        ]

        df = df.merge(splits, on=["asset", "date"], how="left")
        df["split_ratio"] = df["split_ratio"].fillna(1.0)
        df["split_factor"] = df.groupby("asset")["split_ratio"].cumprod()

        initial_par = df.groupby("asset")["par_value"].transform("first")
        df["adjusted_par_value"] = initial_par * df["split_factor"]
        return df.drop(columns=["split_ratio", "split_factor"])

    def _normalize_by_par_value(self, df: pd.DataFrame) -> pd.DataFrame:
        events = self._classify_corporate_events(df)
        changed_assets = events["asset"].unique() if not events.empty else []

        df_changed = df[df["asset"].isin(changed_assets)].copy()
        df_unchanged = df[~df["asset"].isin(changed_assets)].copy()

        if not df_changed.empty:
            df_changed = self._build_split_adjusted_par_value(df_changed, events)

            latest_date = df["date"].max()
            current_par_value = df_changed.loc[
                df_changed["date"] == latest_date, ["asset", "adjusted_par_value"]
            ].rename(columns={"adjusted_par_value": "current_par_value"})
            df_changed = df_changed.merge(current_par_value, on="asset", how="left")

            for col in ["open", "high", "low", "close", "best_bid", "best_offer"]:
                df_changed[col] = (
                    df_changed[col]
                    / df_changed["adjusted_par_value"]
                    * df_changed["current_par_value"]
                )
            df_changed["volume"] = (
                df_changed["volume"]
                * df_changed["adjusted_par_value"]
                / df_changed["current_par_value"]
            )
            df_changed["number_of_shares"] = (
                df_changed["number_of_shares"]
                * df_changed["adjusted_par_value"]
                / df_changed["current_par_value"]
            )
            df_changed = df_changed.drop(
                columns=["adjusted_par_value", "current_par_value"]
            )

        df = pd.concat([df_changed, df_unchanged], ignore_index=True)
        return df.drop(columns=["par_value"])

    def _normalize_by_number_of_shares(
            self, df: pd.DataFrame, bonus_events: pd.DataFrame
        ) -> pd.DataFrame:
        bonus_assets = (
            list(bonus_events["asset"].unique()) if not bonus_events.empty else []
        )
        if not bonus_assets:
            return df.drop(columns=["number_of_shares"])

        df = df.sort_values(["asset", "date"]).copy()
        latest_date = df["date"].max()
        current_shares = df.loc[
            df["date"] == latest_date, ["asset", "number_of_shares"]
        ].rename(columns={"number_of_shares": "current_number_of_shares"})
        df = df.merge(current_shares, on="asset", how="left")

        for col in ["open", "high", "low", "close", "best_bid", "best_offer"]:
            df.loc[df["asset"].isin(bonus_assets), col] = (
                df.loc[df["asset"].isin(bonus_assets), col]
                * df.loc[df["asset"].isin(bonus_assets), "number_of_shares"]
                / df.loc[df["asset"].isin(bonus_assets), "current_number_of_shares"]
            )

        return df.drop(columns=["number_of_shares", "current_number_of_shares"])

    def _compute_market_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        df["market_capitalization"] = df["number_of_shares"] * df["close"]
        df["turnover_ratio"] = df["mad"] / df["market_capitalization"]
        return df

    def _compute_dominance_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.merge(
            df.groupby("date", as_index=False)["market_capitalization"]
            .sum()
            .rename(columns={"market_capitalization": "total_market_cap"}),
            on="date",
            how="left",
        )
        df["market_cap_dominance"] = (
            df["market_capitalization"] / df["total_market_cap"]
        )

        df = df.merge(
            df.groupby("date", as_index=False)["mad"]
            .sum()
            .rename(columns={"mad": "total_mad"}),
            on="date",
            how="left",
        )
        df["volume_dominance"] = df["mad"] / df["total_mad"]
        return df.drop(columns=["total_market_cap", "total_mad"])

    def _compute_spread_metrics(self, df: pd.DataFrame) -> pd.DataFrame:
        df["bid_offer_spread"] = (df["best_offer"] / df["best_bid"]) - 1
        df["close_offer_spread"] = (df["best_offer"] / df["close"]) - 1
        df["close_bid_spread"] = (df["best_bid"] / df["close"]) - 1
        df["pct_change"] = df.groupby("asset")["close"].pct_change().fillna(0)
        return df

    def get_market(self) -> pd.DataFrame:
        self._merge_info()
        df = self._merge_prices_and_transactions()
        df, bonus_events = self._process_bonus_share_events(df)
        df = self._normalize_by_par_value(df)
        df = self._compute_market_metrics(df)
        df = self._compute_dominance_metrics(df)
        df = self._normalize_by_number_of_shares(df, bonus_events)
        df = self._compute_spread_metrics(df)
        return df.sort_values(["date", "asset"], ignore_index=True)

    def get_orders(self, df_market: pd.DataFrame) -> pd.DataFrame:
        raw_close = self.df_prices[["asset", "date", "close"]].rename(
            columns={"close": "raw_close"}
        )
        price_ratio = df_market[["asset", "date", "close"]].merge(
            raw_close, on=["asset", "date"], how="left"
        )
        price_ratio["price_ratio"] = price_ratio["close"] / price_ratio["raw_close"]

        orders = self.df_transactions[
            [
                "asset",
                "price",
                "quantity",
                "quantity_mad",
                "number_of_contracts",
                "market",
                "date",
            ]
        ].merge(
            price_ratio[["asset", "date", "price_ratio"]],
            on=["asset", "date"],
            how="left",
        )
        orders["price_ratio"] = orders["price_ratio"].fillna(1.0)
        orders["price"] = orders["price"] * orders["price_ratio"]
        orders["quantity"] = orders["quantity"] / orders["price_ratio"]

        return orders.drop(columns=["price_ratio"]).sort_values(
            ["date", "asset"], ignore_index=True
        )

    def save_market(self, df: pd.DataFrame) -> None:
        client = get_client()
        pull_warehouse(client, MARKET_WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{MARKET_WAREHOUSE_NAME}.duckdb")
        )
        try:
            con.execute(f"CREATE OR REPLACE TABLE {FACT_MARKET} AS SELECT * FROM df")
        finally:
            con.close()
        push_warehouse(client, MARKET_WAREHOUSE_NAME, BUCKET_READY)

    def save_orders(self, df: pd.DataFrame) -> None:
        client = get_client()
        pull_warehouse(client, MARKET_WAREHOUSE_NAME, BUCKET_READY)
        con = duckdb.connect(
            str(ROOT_PATH / "data" / "warehouse" / f"{MARKET_WAREHOUSE_NAME}.duckdb")
        )
        try:
            con.execute(f"CREATE OR REPLACE TABLE {FACT_ORDERS} AS SELECT * FROM df")
        finally:
            con.close()
        push_warehouse(client, MARKET_WAREHOUSE_NAME, BUCKET_READY)


def main() -> None:
    setup_logging("process_market")
    processor = ProcessMarket()
    df_market = processor.get_market()
    df_orders = processor.get_orders(df_market)
    processor.save_market(df_market)
    processor.save_orders(df_orders)


if __name__ == "__main__":
    main()
