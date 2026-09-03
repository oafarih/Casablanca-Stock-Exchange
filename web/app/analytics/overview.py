import pandas as pd


def _latest(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["date"] == df["date"].max()]


def breadth_counts(df: pd.DataFrame) -> dict:
    latest = _latest(df)
    return {
        "advancers": int((latest["pct_change"] > 0).sum()),
        "decliners": int((latest["pct_change"] < 0).sum()),
        "unchanged": int((latest["pct_change"] == 0).sum()),
    }


def top_movers(df: pd.DataFrame, n: int = 5) -> tuple[pd.DataFrame, pd.DataFrame]:
    latest = _latest(df).sort_values("pct_change", ascending=False)
    cols = ["symbol", "asset", "pct_change"]
    gainers = latest.head(n)[cols].reset_index(drop=True)
    losers = latest.tail(n)[cols].sort_values("pct_change")[cols].reset_index(drop=True)
    return gainers, losers


def dominance_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    latest = _latest(df)
    return latest[["symbol", "asset", "market_capitalization", "pct_change"]].reset_index(drop=True)


def _daily_total_snapshot(df: pd.DataFrame, value_col: str) -> tuple[float, float]:
    totals = df.groupby("date")[value_col].sum().sort_index()
    latest = totals.iloc[-1]
    previous = totals.iloc[-2] if len(totals) > 1 else latest
    pct = ((latest - previous) / previous * 100) if previous else 0.0
    return float(latest), float(pct)


def market_cap_snapshot(df: pd.DataFrame) -> tuple[float, float]:
    return _daily_total_snapshot(df, "market_capitalization")


def daily_volume_snapshot(df: pd.DataFrame) -> tuple[float, float]:
    return _daily_total_snapshot(df, "mad")
