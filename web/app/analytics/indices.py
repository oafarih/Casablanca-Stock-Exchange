import pandas as pd

BROAD_MARKET_INDEX_SYMBOLS = ["MASI", "MSI20", "MASIE", "MASID", "MASIR", "MASRN", "ESGI", "MASIMS"]


def index_snapshot(df_index: pd.DataFrame, history_len: int = 30) -> pd.DataFrame:
    d = df_index[df_index["symbol"].isin(BROAD_MARKET_INDEX_SYMBOLS)].sort_values(["symbol", "time"]).copy()
    d["pct_change"] = d.groupby("symbol")["close"].pct_change() * 100

    latest = d.groupby("symbol", as_index=False).last()[["symbol", "asset", "close", "pct_change"]]
    history = d.groupby("symbol")["close"].apply(lambda s: s.tail(history_len).tolist())
    latest = latest.merge(history.rename("history"), on="symbol")
    return latest.set_index("symbol").loc[BROAD_MARKET_INDEX_SYMBOLS].reset_index()


def index_ohlc(df_index: pd.DataFrame, symbol: str = "MASI") -> pd.DataFrame:
    d = df_index[df_index["symbol"] == symbol].sort_values("time")
    return d[["time", "open", "high", "low", "close"]]
