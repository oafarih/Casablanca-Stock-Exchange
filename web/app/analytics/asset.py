import pandas as pd


def _asset_slice(df: pd.DataFrame, symbol: str, start_date) -> pd.DataFrame:
    start = pd.Timestamp(start_date)
    return df.loc[(df["symbol"] == symbol) & (df["date"] >= start)].sort_values("date").copy()


def volume_profile(df_orders: pd.DataFrame, asset: str, start_date, n_bins: int) -> pd.DataFrame:
    start = pd.Timestamp(start_date)
    data = df_orders.loc[(df_orders["asset"] == asset) & (df_orders["date"] >= start)].copy()
    price_min, price_max = int(data["price"].min()), int(data["price"].max())
    bin_size = max(int((price_max - price_min) / n_bins), 1)
    data["price_bin"] = pd.cut(
        data["price"], bins=range(price_min, price_max + bin_size, bin_size), right=False
    )
    out = data.groupby("price_bin", as_index=False)["quantity_mad"].sum()
    out["price_bin"] = out["price_bin"].astype(str)
    return out


def cumulative_returns(df: pd.DataFrame, symbol: str, start_date) -> pd.DataFrame:
    data = _asset_slice(df, symbol, start_date)
    data["cumulative_return"] = (data["pct_change"].fillna(0) + 1).cumprod() - 1
    return data[["date", "cumulative_return"]]


def drawdown(df: pd.DataFrame, symbol: str, start_date) -> pd.DataFrame:
    data = _asset_slice(df, symbol, start_date)
    data["drawdown"] = (data["close"] / data["close"].cummax()) - 1
    return data[["date", "drawdown"]]


def rolling_volatility(df: pd.DataFrame, symbol: str, start_date, window: int) -> pd.DataFrame:
    data = _asset_slice(df, symbol, start_date)
    data["volatility"] = data["pct_change"].rolling(window).std() * (252**0.5)
    return data[["date", "volatility"]]


def rolling_turnover_ratio(df: pd.DataFrame, symbol: str, start_date, window: int) -> pd.DataFrame:
    data = _asset_slice(df, symbol, start_date)
    scaled = data["turnover_ratio"] * (252**0.5)
    data["turnover_ratio_ma"] = scaled.rolling(window=window, min_periods=1).mean()
    return data[["date", "turnover_ratio_ma"]]


def market_cap_dominance(df: pd.DataFrame, symbol: str, start_date) -> pd.DataFrame:
    data = _asset_slice(df, symbol, start_date)
    return data[["date", "market_cap_dominance", "market_capitalization"]]


def asset_correlation(df: pd.DataFrame, symbol: str, start_date, top_n: int | None = None) -> pd.Series:
    start = pd.Timestamp(start_date)
    pivot = df.loc[df["date"] >= start].pivot_table(index="date", columns="symbol", values="pct_change")
    corr_matrix = pivot.fillna(0).corr()

    if symbol not in corr_matrix.index:
        raise ValueError(f"{symbol} not found in correlation matrix.")

    corr = corr_matrix[symbol].drop(symbol, errors="ignore").sort_values(ascending=False)
    if top_n:
        corr = pd.concat([corr.head(top_n), corr.tail(top_n)])
        corr = corr[~corr.index.duplicated(keep="first")]
    return corr


def rolling_sharpe_ratio(
        df: pd.DataFrame,
        symbol: str,
        start_date,
        window: int,
        risk_free_rate: float = 0.025,
        annualization_factor: int = 252,
    ) -> pd.DataFrame:
    data = _asset_slice(df, symbol, start_date)
    excess = data["pct_change"].fillna(0) - risk_free_rate / annualization_factor
    roll_mean = excess.rolling(window=window, min_periods=1).mean()
    roll_std = excess.rolling(window=window, min_periods=1).std(ddof=0).replace(0, float("nan"))
    data["sharpe"] = (annualization_factor**0.5) * (roll_mean / roll_std)
    return data[["date", "sharpe"]]
