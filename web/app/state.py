import pandas as pd
import plotly.graph_objects as go
import reflex as rx

from app.components.market_charts import (
    index_candlestick_figure,
    market_cap_evolution_figure,
    market_daily_volume_figure,
)
from app.data import FACT_INDEX, FACT_MARKET

RANGE_OPTIONS = ["1M", "3M", "6M", "1Y", "YTD", "All"]
MA_WINDOW_OPTIONS = [5, 10, 20, 50, 100]

_RANGE_DAYS = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365}


def _cutoff(max_date: pd.Timestamp, range_key: str) -> pd.Timestamp | None:
    if range_key == "All":
        return None
    if range_key == "YTD":
        return pd.Timestamp(year=max_date.year, month=1, day=1)
    return max_date - pd.Timedelta(days=_RANGE_DAYS[range_key])


class DashboardState(rx.State):
    range_key: str = "1Y"
    ma_window: int = 20

    def set_range(self, key: str):
        self.range_key = key

    def set_ma_window(self, window: int):
        self.ma_window = window

    @rx.var
    def index_candlestick_fig(self) -> go.Figure:
        cutoff = _cutoff(FACT_INDEX["time"].max(), self.range_key)
        return index_candlestick_figure(FACT_INDEX, start_date=cutoff)

    @rx.var
    def market_cap_fig(self) -> go.Figure:
        cutoff = _cutoff(FACT_MARKET["date"].max(), self.range_key)
        return market_cap_evolution_figure(FACT_MARKET, window=self.ma_window, start_date=cutoff)

    @rx.var
    def daily_volume_fig(self) -> go.Figure:
        cutoff = _cutoff(FACT_MARKET["date"].max(), self.range_key)
        return market_daily_volume_figure(FACT_MARKET, window=self.ma_window, start_date=cutoff)
