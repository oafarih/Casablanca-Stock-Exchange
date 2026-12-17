import pandas as pd
from sqlalchemy import Engine

from app.constants import (
    ASSETS,
    ISIN_CHANGE,
    NAME_CHANGE,
    REMOVED_ASSETS,
    SHARE_EXCHANGES,
    SYMBOL_CHANGE,
)
from app.db.models import (
    Asset,
    BulletinIndex,
    BulletinPrice,
    BulletinTransaction,
    CorporateAction,
    MarketDaily,
    MarketOrder,
)
from app.db.ops import read_frame, replace_frame
from app.db.session import get_engine
from app.log import logged

SPLIT_TOLERANCE = 0.10
MATERIAL_SHARES_THRESHOLD = 0.15

BONUS_SHARE_DROP_THRESHOLD = -0.10
BONUS_SHARE_SEARCH_WINDOW = 60
BONUS_SHARE_RATIO_TOLERANCE = 0.10

TRANSIENT_WINDOW = 5

SPLIT_EVENT = "split"
SHARE_EXCHANGE_EVENT = "share_exchange"
BONUS_SHARES_EVENT = "bonus_shares"
LISTING_EVENT = "listing"
DELISTING_EVENT = "delisting"
NAME_CHANGE_EVENT = "name_change"
ISIN_CHANGE_EVENT = "isin_change"
LISTING_EVENTS = (LISTING_EVENT, DELISTING_EVENT)
IDENTITY_EVENTS = (NAME_CHANGE_EVENT, ISIN_CHANGE_EVENT)

KNOWN_ASSETS = {**REMOVED_ASSETS, **ASSETS}
NEXT_NAMES = {old: new for old, (new, _) in NAME_CHANGE.items()}
PREVIOUS_NAMES = {new: (old, pd.Timestamp(day)) for old, (new, day) in NAME_CHANGE.items()}
PREVIOUS_SYMBOLS = {new: (old, pd.Timestamp(day)) for old, (new, day) in SYMBOL_CHANGE.items()}
ONE_DAY = pd.Timedelta(days=1)
PRICE_ADJUSTING_EVENTS = (SPLIT_EVENT, SHARE_EXCHANGE_EVENT)
NEW_SHARES_PER_OLD_EVENTS = (SPLIT_EVENT, SHARE_EXCHANGE_EVENT)

DAILY_COLUMNS = ["asset", "symbol", "date", "par_value", "number_of_shares", "close"]
PREVIOUS_COLUMNS = ["date", "par_value", "number_of_shares", "close", "price_ratio"]
ACTION_COLUMNS = [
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
UNKNOWN = "unknown"
SAME_FACTOR = 1e-9

EVENT_LEADS = {
    SPLIT_EVENT: lambda a: (
        f"stock split. The par value changed while share capital stayed within "
        f"{SPLIT_TOLERANCE:.0%}, so each old share became {_number(a.share_ratio, 4)} new shares."
    ),
    SHARE_EXCHANGE_EVENT: lambda a: (
        f"share exchange (merger or consolidation) declared in SHARE_EXCHANGES in "
        f"constants.py: {SHARE_EXCHANGES[a.current_asset][1]} old shares became "
        f"{SHARE_EXCHANGES[a.current_asset][2]} new shares, so each old share became "
        f"{_number(a.share_ratio, 4)} new shares."
    ),
    BONUS_SHARES_EVENT: lambda a: (
        f"bonus share issue (free shares). The close fell {abs(a.close_pct):.2%} in one "
        f"session with the par value and share count unchanged, implying "
        f"{_number(a.implied_ratio, 4)} shares for each share held. The bulletin raised the "
        f"share count to {_number(a.shares_after)} (ratio {_number(a.share_ratio, 4)}) on "
        f"{_day(a.related_date)}, so share counts from {_day(a.date)} until then are "
        f"backdated to the new count."
    ),
    "capital_increase": lambda a: (
        f"capital increase. Shares outstanding and share capital both rose by more than "
        f"{SPLIT_TOLERANCE:.0%}."
    ),
    "capital_reduction": lambda a: (
        f"capital reduction. Share capital fell by more than {SPLIT_TOLERANCE:.0%}."
    ),
    "no_price_effect": lambda a: (
        f"small change in shares outstanding or par value (the share count moved by "
        f"{SPLIT_TOLERANCE:.0%} or less), treated as having no effect on the share price."
    ),
    "review": lambda a: (
        "unclassified change in shares outstanding and par value that fits neither a split "
        "nor a capital increase or reduction; worth checking against the bulletin."
    ),
}


def _number(value, decimals: int = 0) -> str:
    return UNKNOWN if pd.isna(value) else f"{value:,.{decimals}f}"


def _percent(value) -> str:
    return UNKNOWN if pd.isna(value) else f"{value:+.2%}"


def _day(value) -> str:
    return UNKNOWN if pd.isna(value) else pd.Timestamp(value).date().isoformat()


def _change(before, after) -> str:
    if pd.isna(before) or pd.isna(after) or before == 0:
        return ""
    return f" ({_percent(after / before - 1)})"


def _as_of(history: dict, value, day: pd.Timestamp):
    while value in history and day < history[value][1]:
        value = history[value][0]
    return value


def _latest_name(name: str) -> str:
    while name in NEXT_NAMES:
        name = NEXT_NAMES[name]
    return name


def _name_and_symbol(name: str, symbol) -> str:
    return f"{name} ({symbol})" if isinstance(symbol, str) else name


def _asset_label(action) -> str:
    label = _name_and_symbol(action.asset, action.symbol)
    if (action.asset, action.symbol) == (action.current_asset, action.current_symbol):
        return label
    current = _name_and_symbol(action.current_asset, action.current_symbol)
    return f"{label}, known today as {current}"


def _describe_name_change(action) -> str:
    old_symbol = _as_of(PREVIOUS_SYMBOLS, action.current_symbol, action.date - ONE_DAY)
    renamed = (
        f"{_asset_label(action)}: renamed from {_name_and_symbol(action.old_value, old_symbol)} "
        f"to {_name_and_symbol(action.new_value, action.symbol)} on {_day(action.date)}"
    )
    return (
        f"{renamed}, as recorded in NAME_CHANGE in constants.py. Bulletins before that date "
        f"list it as {action.old_value}; the extraction maps that name to the current one, so "
        f"its history is a single series."
    )


def _describe_isin_change(action) -> str:
    return (
        f"{_asset_label(action)}: ISIN changed from {action.old_value} to {action.new_value} on "
        f"{_day(action.date)}, as recorded in ISIN_CHANGE in constants.py. The extraction maps "
        f"the old ISIN to the new one, so its history is a single series."
    )


def _describe_listing(action) -> str:
    return (
        f"{_asset_label(action)} first appears in the daily bulletins on {_day(action.date)}, "
        f"with {_number(action.shares_after)} shares outstanding, a par value of "
        f"{_number(action.par_value_after, 2)} MAD and a close of "
        f"{_number(action.close_after, 2)} MAD. No earlier bulletin lists it, so this is its "
        f"listing or the first bulletin that includes it."
    )


def _describe_delisting(action) -> str:
    return (
        f"{_asset_label(action)} last appears in the daily bulletins on {_day(action.date)}, "
        f"with {_number(action.shares_after)} shares outstanding and a last close of "
        f"{_number(action.close_after, 2)} MAD. Every bulletin from "
        f"{_day(action.related_date)} on leaves it out, so it was delisted or stopped being "
        f"reported after this session."
    )


def _par_value_change(action) -> str:
    if action.par_value_before == action.par_value_after:
        return f"with the par value unchanged at {_number(action.par_value_after, 2)} MAD"
    return (
        f"and the par value from {_number(action.par_value_before, 2)} to "
        f"{_number(action.par_value_after, 2)} MAD"
    )


def _describe_change(action) -> str:
    capital_before = action.shares_before * action.par_value_before
    capital_after = action.shares_after * action.par_value_after
    parts = [
        f"{_asset_label(action)}, {_day(action.date)}: {EVENT_LEADS[action.event_type](action)}",
        (
            f"Shares outstanding went from {_number(action.shares_before)} to "
            f"{_number(action.shares_after)}{_change(action.shares_before, action.shares_after)} "
            f"{_par_value_change(action)}, so share capital went from "
            f"{_number(capital_before)} to {_number(capital_after)} MAD."
        ),
        (
            f"The close moved from {_number(action.close_before, 2)} MAD on "
            f"{_day(action.previous_date)} to {_number(action.close_after, 2)} MAD"
            f"{_change(action.close_before, action.close_after)}."
        ),
    ]
    if action.reverted is True:
        parts.append(
            f"The share count went back to its earlier level within {TRANSIENT_WINDOW} "
            f"sessions, so this is probably a correction or a typo in the bulletin."
        )
    if pd.isna(action.price_factor):
        parts.append("No adjusted price was available to compare.")
    elif abs(action.price_factor - 1) < SAME_FACTOR:
        parts.append("No adjustment was applied to earlier prices.")
    else:
        parts.append(
            f"In market_daily and market_orders, prices before {_day(action.date)} are "
            f"multiplied by {action.price_factor:.6g} to keep the series continuous."
        )
    return " ".join(parts)


ACTION_DESCRIPTIONS = {
    LISTING_EVENT: _describe_listing,
    DELISTING_EVENT: _describe_delisting,
    NAME_CHANGE_EVENT: _describe_name_change,
    ISIN_CHANGE_EVENT: _describe_isin_change,
}


def _describe_action(action) -> str:
    return ACTION_DESCRIPTIONS.get(action.event_type, _describe_change)(action)


class ProcessMarket:
    def __init__(self, engine: Engine | None = None) -> None:
        self.engine = engine or get_engine()
        with self.engine.connect() as conn:
            self.df_info = read_frame(conn, Asset)
            self.df_prices = read_frame(conn, BulletinPrice)
            self.df_transactions = read_frame(conn, BulletinTransaction)
            self.df_index = read_frame(conn, BulletinIndex)
        if self.df_info.empty:
            raise RuntimeError(
                "assets table is empty: it must hold the symbol list before prices can be normalized."
            )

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
            return SPLIT_EVENT, par_ratio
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
            window: int = TRANSIENT_WINDOW,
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

    def _share_exchange_events(self, df: pd.DataFrame) -> pd.DataFrame:
        rows = []
        for asset, (day, old_shares, new_shares) in SHARE_EXCHANGES.items():
            dates = df.loc[
                (df["asset"] == asset) & (df["date"] >= pd.Timestamp(day)), "date"
            ]
            if not dates.empty:
                rows.append(
                    {
                        "asset": asset,
                        "date": dates.min(),
                        "event_type": SHARE_EXCHANGE_EVENT,
                        "split_ratio": old_shares / new_shares,
                    }
                )
        return pd.DataFrame(rows, columns=["asset", "date", "event_type", "split_ratio"])

    def _apply_share_exchanges(
            self, df: pd.DataFrame, events: pd.DataFrame
        ) -> pd.DataFrame:
        exchanges = self._share_exchange_events(df)
        if exchanges.empty:
            return events
        if events.empty:
            return exchanges
        keys = pd.MultiIndex.from_frame(exchanges[["asset", "date"]])
        replaced = pd.MultiIndex.from_frame(events[["asset", "date"]]).isin(keys)
        return pd.concat([events[~replaced], exchanges], ignore_index=True)

    def _classify_corporate_events(self, df: pd.DataFrame) -> pd.DataFrame:
        events = self._detect_corporate_events(df)
        if events.empty:
            return self._apply_share_exchanges(df, events)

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
        return self._apply_share_exchanges(df, events)

    def _build_split_adjusted_par_value(
            self, df: pd.DataFrame, events: pd.DataFrame
        ) -> pd.DataFrame:
        df = df.sort_values(["asset", "date"]).copy()
        splits = events.loc[
            events["event_type"].isin(PRICE_ADJUSTING_EVENTS),
            ["asset", "date", "split_ratio"],
        ]

        df = df.merge(splits, on=["asset", "date"], how="left")
        df["split_ratio"] = df["split_ratio"].fillna(1.0)
        df["split_factor"] = df.groupby("asset")["split_ratio"].cumprod()

        initial_par = df.groupby("asset")["par_value"].transform("first")
        df["adjusted_par_value"] = initial_par * df["split_factor"]
        return df.drop(columns=["split_ratio", "split_factor"])

    def _normalize_by_par_value(
            self, df: pd.DataFrame, events: pd.DataFrame
        ) -> pd.DataFrame:
        changed_assets = events["asset"].unique() if not events.empty else []

        df_changed = df[df["asset"].isin(changed_assets)].copy()
        df_unchanged = df[~df["asset"].isin(changed_assets)].copy()

        if not df_changed.empty:
            df_changed = self._build_split_adjusted_par_value(df_changed, events)
            df_changed["current_par_value"] = df_changed.groupby("asset")[
                "adjusted_par_value"
            ].transform("last")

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
        df["current_number_of_shares"] = df.groupby("asset")["number_of_shares"].transform(
            "last"
        )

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

    @logged
    def get_market(self) -> pd.DataFrame:
        self._merge_info()
        df = self._merge_prices_and_transactions()
        self.df_daily = df[DAILY_COLUMNS].copy()
        df, self.bonus_events = self._process_bonus_share_events(df)
        self.share_events = self._classify_corporate_events(df)
        df = self._normalize_by_par_value(df, self.share_events)
        df = self._compute_market_metrics(df)
        df = self._compute_dominance_metrics(df)
        df = self._normalize_by_number_of_shares(df, self.bonus_events)
        df = self._compute_spread_metrics(df)
        return df.sort_values(["date", "asset"], ignore_index=True)

    @logged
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

    def _daily_with_previous(self, df_market: pd.DataFrame) -> pd.DataFrame:
        adjusted = df_market[["asset", "date", "close"]].rename(
            columns={"close": "adjusted_close"}
        )
        daily = self.df_daily.merge(adjusted, on=["asset", "date"], how="left")
        daily = daily.sort_values(["asset", "date"], ignore_index=True)
        daily["price_ratio"] = daily["adjusted_close"] / daily["close"]
        previous = daily.groupby("asset")[PREVIOUS_COLUMNS].shift()
        previous.columns = [f"previous_{col}" for col in PREVIOUS_COLUMNS]
        return pd.concat([daily, previous], axis=1)

    def _bonus_share_actions(self) -> pd.DataFrame:
        if self.bonus_events.empty:
            return pd.DataFrame(columns=["asset", "date", "event_type"])
        bonus = self.bonus_events.rename(
            columns={"detachment_date": "date", "share_update_date": "related_date"}
        )
        return bonus.assign(event_type=BONUS_SHARES_EVENT)

    def _share_change_actions(self, bonus: pd.DataFrame) -> pd.DataFrame:
        events = self.share_events
        if events.empty or "event_type" not in events:
            return pd.DataFrame(columns=["asset", "date", "event_type"])
        columns = [
            col
            for col in ("asset", "date", "event_type", "split_ratio", "reverted")
            if col in events
        ]
        keys = pd.MultiIndex.from_frame(bonus[["asset", "date"]])
        is_bonus = pd.MultiIndex.from_frame(events[["asset", "date"]]).isin(keys)
        return events.loc[~is_bonus, columns]

    def _listing_actions(self, daily: pd.DataFrame) -> pd.DataFrame:
        sessions = pd.Series(sorted(daily["date"].unique()))
        spans = daily.groupby("asset")["date"].agg(["min", "max"])
        listings = (
            spans.loc[spans["min"] > sessions.iloc[0], "min"]
            .rename("date")
            .reset_index()
            .assign(event_type=LISTING_EVENT)
        )
        delisted = spans.loc[spans["max"] < sessions.iloc[-1], "max"]
        delistings = delisted.rename("date").reset_index().assign(
            event_type=DELISTING_EVENT,
            related_date=sessions.searchsorted(delisted.values, side="right"),
        )
        delistings["related_date"] = sessions.iloc[delistings["related_date"]].values
        return pd.concat([listings, delistings], ignore_index=True)

    @staticmethod
    def _identity_actions(daily: pd.DataFrame) -> pd.DataFrame:
        changes = [
            (NAME_CHANGE_EVENT, _latest_name(new), old, new, day)
            for old, (new, day) in NAME_CHANGE.items()
        ] + [
            (ISIN_CHANGE_EVENT, _latest_name(KNOWN_ASSETS[new]), old, new, day)
            for old, (new, day) in ISIN_CHANGE.items()
            if new in KNOWN_ASSETS
        ]
        actions = pd.DataFrame(
            changes, columns=["event_type", "asset", "old_value", "new_value", "date"]
        )
        actions["date"] = pd.to_datetime(actions["date"])
        return actions.loc[actions["asset"].isin(set(daily["asset"]))]

    @staticmethod
    def _fill_action_values(actions: pd.DataFrame) -> pd.DataFrame:
        identity = actions["event_type"].isin(IDENTITY_EVENTS)
        listing = actions["event_type"].isin(LISTING_EVENTS) | identity
        bonus = actions["event_type"] == BONUS_SHARES_EVENT
        per_old_share = actions["event_type"].isin(NEW_SHARES_PER_OLD_EVENTS)

        actions["par_value_after"] = actions["par_value"].where(~identity)
        actions["shares_after"] = actions["number_of_shares"].where(
            ~bonus, actions.get("new_shares")
        ).where(~identity)
        actions["close_after"] = actions["close"].where(~identity)
        for before, previous in (
            ("par_value_before", "previous_par_value"),
            ("shares_before", "previous_number_of_shares"),
            ("close_before", "previous_close"),
        ):
            actions[before] = actions[previous].where(~listing)
        actions["previous_date"] = actions["previous_date"].where(~listing)
        actions["price_factor"] = (
            actions["previous_price_ratio"] / actions["price_ratio"]
        ).where(~listing)

        share_ratio = actions["shares_after"] / actions["shares_before"]
        share_ratio = share_ratio.where(~per_old_share, 1 / actions["split_ratio"])
        share_ratio = share_ratio.where(~bonus, actions["actual_ratio"])
        actions["share_ratio"] = share_ratio.where(~listing)
        return actions

    @logged
    def get_corporate_actions(self, df_market: pd.DataFrame) -> pd.DataFrame:
        daily = self._daily_with_previous(df_market)
        if daily.empty:
            return pd.DataFrame(columns=ACTION_COLUMNS)
        bonus = self._bonus_share_actions()
        actions = pd.concat(
            [
                frame
                for frame in (
                    self._share_change_actions(bonus),
                    bonus,
                    self._listing_actions(daily),
                    self._identity_actions(daily),
                )
                if not frame.empty
            ],
            ignore_index=True,
        )
        if actions.empty:
            return pd.DataFrame(columns=ACTION_COLUMNS)

        for col in ("split_ratio", "actual_ratio", "new_shares", "implied_ratio", "close_pct"):
            actions[col] = pd.to_numeric(actions.get(col), errors="coerce")
        actions["related_date"] = pd.to_datetime(actions.get("related_date"))
        for col in ("reverted", "old_value", "new_value"):
            if col not in actions:
                actions[col] = None
        actions = actions.drop(columns=["symbol"], errors="ignore").merge(
            daily, on=["asset", "date"], how="left"
        )
        actions = self._fill_action_values(actions)
        symbols = daily.groupby("asset")["symbol"].last()
        actions["current_asset"] = actions["asset"]
        actions["current_symbol"] = actions["symbol"].fillna(actions["asset"].map(symbols))
        actions["asset"] = [
            _as_of(PREVIOUS_NAMES, name, day)
            for name, day in zip(actions["current_asset"], actions["date"])
        ]
        actions["symbol"] = [
            _as_of(PREVIOUS_SYMBOLS, symbol, day)
            for symbol, day in zip(actions["current_symbol"], actions["date"])
        ]
        actions["reverted"] = actions["reverted"].astype(object).where(
            actions["reverted"].notna(), None
        )
        actions["description"] = [
            _describe_action(action) for action in actions.itertuples(index=False)
        ]
        return actions[ACTION_COLUMNS].sort_values(
            ["date", "asset", "event_type"], ignore_index=True
        )

    @logged
    def save_market(self, df: pd.DataFrame) -> int:
        with self.engine.begin() as conn:
            return replace_frame(conn, MarketDaily, df)

    @logged
    def save_orders(self, df: pd.DataFrame) -> int:
        with self.engine.begin() as conn:
            return replace_frame(conn, MarketOrder, df)

    @logged
    def save_corporate_actions(self, df: pd.DataFrame) -> int:
        with self.engine.begin() as conn:
            return replace_frame(conn, CorporateAction, df)


@logged
def main() -> None:
    processor = ProcessMarket()
    df_market = processor.get_market()
    df_orders = processor.get_orders(df_market)
    df_actions = processor.get_corporate_actions(df_market)
    processor.save_market(df_market)
    processor.save_orders(df_orders)
    processor.save_corporate_actions(df_actions)


if __name__ == "__main__":
    main()
