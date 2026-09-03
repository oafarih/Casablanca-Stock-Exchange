import pandas as pd


def market_cap_evolution(df: pd.DataFrame, window: int) -> pd.DataFrame:
    out = df.groupby("date", as_index=False)["market_capitalization"].sum()
    out = out.sort_values("date")
    out["moving_average"] = out["market_capitalization"].rolling(window=window, min_periods=1).mean()
    return out


def market_daily_volume(df: pd.DataFrame, window: int) -> pd.DataFrame:
    out = df.groupby("date", as_index=False)["mad"].sum()
    out = out.sort_values("date")
    out["moving_average"] = out["mad"].rolling(window=window, min_periods=1).mean()
    return out


def market_breadth(df: pd.DataFrame, window: int) -> pd.DataFrame:
    tmp = df.copy()
    tmp["increasing"] = (tmp["pct_change"] > 0).astype(int)
    out = tmp.groupby("date", as_index=False)["increasing"].mean()
    out["pct_increasing"] = out["increasing"] * 100
    out = out.drop(columns="increasing").sort_values("date")
    out["moving_average"] = out["pct_increasing"].rolling(window=window, min_periods=1).mean()
    return out


def market_assets_activity(df: pd.DataFrame, threshold: float, window: int) -> pd.DataFrame:
    tmp = df.copy()
    tmp["active"] = (tmp["mad"] > threshold).astype(int)
    out = tmp.groupby("date", as_index=False)["active"].mean()
    out["pct_active"] = out["active"] * 100
    out = out.drop(columns="active").sort_values("date")
    out["moving_average"] = out["pct_active"].rolling(window=window, min_periods=1).mean()
    return out


def market_turnover_ratio(df: pd.DataFrame, window: int) -> pd.DataFrame:
    out = df.groupby("date", as_index=False)[["market_capitalization", "mad"]].sum()
    out["turnover_ratio"] = (out["mad"] / out["market_capitalization"]) * 100
    out = out.sort_values("date")
    out = out[out["turnover_ratio"] < out["turnover_ratio"].quantile(0.999)]
    out["moving_average"] = out["turnover_ratio"].rolling(window=window, min_periods=1).mean()
    return out


def market_concentration(df: pd.DataFrame, top_n: int) -> pd.DataFrame:
    tmp = df.copy()
    tmp["week"] = tmp["date"].dt.to_period("W").apply(lambda r: r.start_time)
    weekly = tmp.groupby(["week", "asset"], as_index=False).agg(
        mad=("mad", "sum"), market_capitalization=("market_capitalization", "max")
    )

    rows = []
    for week, group in weekly.groupby("week"):
        top_assets = group.sort_values("market_capitalization", ascending=False).head(top_n)["asset"]
        total = group["mad"].sum()
        topx = group.loc[group["asset"].isin(top_assets), "mad"].sum()
        rows.append({"week": week, "share_pct": 100 * topx / total if total > 0 else 0})
    return pd.DataFrame(rows).sort_values("week")


def _sector_share_pivot(df: pd.DataFrame, value_col: str, last_n_dates: int) -> pd.DataFrame:
    sector_sum = df.groupby(["sector_abbreviation", "date"], as_index=False)[value_col].sum()
    total = df.groupby("date", as_index=False)[value_col].sum().rename(columns={value_col: "_total"})
    sector_sum = sector_sum.merge(total, on="date", how="left")
    sector_sum["_share"] = sector_sum[value_col] / sector_sum["_total"]

    pivot = sector_sum.pivot_table(index="date", columns="sector_abbreviation", values="_share").fillna(0) * 100
    pivot = pivot.sort_index().iloc[-last_n_dates:]
    sorted_cols = pivot.mean(axis=0).sort_values(ascending=False).index
    return pivot[sorted_cols]


def sector_weights(df: pd.DataFrame, last_n_dates: int = 30) -> pd.DataFrame:
    return _sector_share_pivot(df, "market_capitalization", last_n_dates)


def sector_volume_rotation(df: pd.DataFrame, last_n_dates: int = 30) -> pd.DataFrame:
    return _sector_share_pivot(df, "mad", last_n_dates)


def sector_returns_heatmap(
        df: pd.DataFrame,
        weighting: str = "equal",
        timestamp: int | str = 1,
        last_n_dates: int = 30,
    ) -> tuple[pd.DataFrame, str]:
    d = df.sort_values(["asset", "date"]).copy()

    if isinstance(timestamp, int):
        d["return"] = d.groupby("asset")["close"].pct_change(timestamp).fillna(0)
        label = f"{timestamp}-Day" if timestamp != 1 else "Daily"
    elif isinstance(timestamp, str):
        if timestamp.upper() == "MTD":
            freq = "M"
        elif timestamp.upper() == "YTD":
            freq = "Y"
        else:
            raise ValueError("timestamp as str must be one of {'MTD', 'YTD'}")
        period = d["date"].dt.to_period(freq)
        open_group = d.sort_values("date").groupby(["asset", period])["open"].transform("first")
        d["return"] = (d["close"] / open_group) - 1
        label = timestamp.upper()
    else:
        raise ValueError("timestamp must be int or one of {'MTD', 'YTD'}")

    if weighting == "equal":
        sector_ret = d.groupby(["sector_abbreviation", "date"], as_index=False)["return"].mean()
    elif weighting == "market_cap":
        sector_cap = (
            d.groupby(["sector_abbreviation", "date"], as_index=False)["market_capitalization"]
            .sum()
            .rename(columns={"market_capitalization": "sector_market_cap"})
        )
        d = d.merge(sector_cap, on=["sector_abbreviation", "date"], how="left")
        d["_weighted"] = d["return"] * d["market_capitalization"] / d["sector_market_cap"]
        sector_ret = (
            d.groupby(["sector_abbreviation", "date"], as_index=False)["_weighted"]
            .sum()
            .rename(columns={"_weighted": "return"})
        )
    else:
        raise ValueError("weighting must be 'equal' or 'market_cap'.")

    pivot = sector_ret.pivot(index="date", columns="sector_abbreviation", values="return").sort_index()
    pivot = pivot.iloc[-last_n_dates:]
    if isinstance(timestamp, str):
        freq = "M" if timestamp.upper() == "MTD" else "Y"
        this_period = pd.Timestamp.today().to_period(freq)
        pivot = pivot[pivot.index.to_series().dt.to_period(freq) == this_period]
    sorted_cols = pivot.abs().mean().sort_values(ascending=False).index
    return pivot[sorted_cols] * 100, label
