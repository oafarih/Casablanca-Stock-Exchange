import pandas as pd
import plotly.graph_objects as go
import reflex as rx

from app import styles
from app.analytics import indices, market
from app.components.chart_theme import BRASS_SCALE, DIVERGING_SCALE, JADE_SCALE, themed


def _daily_and_average(dates, daily, moving_average, ma_label: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=dates, y=daily, mode="markers", name="Daily",
            marker={"size": 4, "color": styles.RUST, "opacity": 0.6},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=dates, y=moving_average, mode="lines", name=ma_label,
            line={"color": styles.BRASS, "width": 2},
        )
    )
    fig.update_layout(showlegend=False)
    return themed(fig, height=320)


def index_candlestick_figure(
        df_index: pd.DataFrame, symbol: str = "MASI", start_date: pd.Timestamp | None = None
    ) -> go.Figure:
    data = indices.index_ohlc(df_index, symbol)
    if start_date is not None:
        data = data[data["time"] >= start_date]
    fig = go.Figure(
        go.Candlestick(
            x=data["time"],
            open=data["open"],
            high=data["high"],
            low=data["low"],
            close=data["close"],
            increasing={"line": {"color": styles.JADE}},
            decreasing={"line": {"color": styles.RUST}},
            name=symbol,
        )
    )
    fig.update_layout(xaxis_rangeslider_visible=False)
    return themed(fig, height=320)


def index_candlestick_chart(df_index: pd.DataFrame, symbol: str = "MASI") -> rx.Component:
    fig = index_candlestick_figure(df_index, symbol)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_daily_volume_figure(
        df: pd.DataFrame, window: int = 20, start_date: pd.Timestamp | None = None
    ) -> go.Figure:
    data = market.market_daily_volume(df, window)
    if start_date is not None:
        data = data[data["date"] >= start_date]
    return _daily_and_average(
        data["date"],
        data["mad"] / 1e6,
        data["moving_average"] / 1e6,
        f"{window}-Day Average",
    )


def market_daily_volume_chart(df: pd.DataFrame, window: int = 20) -> rx.Component:
    fig = market_daily_volume_figure(df, window)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_cap_evolution_figure(
        df: pd.DataFrame, window: int = 20, start_date: pd.Timestamp | None = None
    ) -> go.Figure:
    data = market.market_cap_evolution(df, window)
    if start_date is not None:
        data = data[data["date"] >= start_date]
    return _daily_and_average(
        data["date"],
        data["market_capitalization"] / 1e9,
        data["moving_average"] / 1e9,
        f"{window}-Day Average",
    )


def market_cap_evolution_chart(df: pd.DataFrame, window: int = 20) -> rx.Component:
    fig = market_cap_evolution_figure(df, window)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_breadth_chart(df: pd.DataFrame, window: int = 20) -> rx.Component:
    data = market.market_breadth(df, window)
    fig = _daily_and_average(
        data["date"], data["pct_increasing"], data["moving_average"],
        f"{window}-Day Average",
    )
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_assets_activity_chart(df: pd.DataFrame, threshold: float = 100_000, window: int = 20) -> rx.Component:
    data = market.market_assets_activity(df, threshold, window)
    fig = _daily_and_average(
        data["date"], data["pct_active"], data["moving_average"],
        f"{window}-Day Average",
    )
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_turnover_ratio_chart(df: pd.DataFrame, window: int = 20) -> rx.Component:
    data = market.market_turnover_ratio(df, window)
    fig = _daily_and_average(
        data["date"], data["turnover_ratio"], data["moving_average"],
        f"{window}-Day Average",
    )
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_concentration_chart(df: pd.DataFrame, top_n: int = 5) -> rx.Component:
    data = market.market_concentration(df, top_n)
    fig = go.Figure(
        go.Scatter(
            x=data["week"], y=data["share_pct"], mode="lines+markers",
            line={"color": styles.BRASS, "width": 2}, marker={"size": 5},
            name=f"Top {top_n} by market cap",
        )
    )
    themed(fig, height=320)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def _sector_heatmap(pivot: pd.DataFrame, colorscale, zmid=None) -> go.Figure:
    fig = go.Figure(
        go.Heatmap(
            x=pivot.index,
            y=pivot.columns,
            z=pivot.T.values,
            colorscale=colorscale,
            zmid=zmid,
            colorbar={"tickfont": {"color": styles.IVORY_MUTED}},
        )
    )
    return themed(fig, height=420)


def sector_weights_chart(df: pd.DataFrame, last_n_dates: int = 30) -> rx.Component:
    pivot = market.sector_weights(df, last_n_dates)
    fig = _sector_heatmap(pivot, BRASS_SCALE)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def sector_volume_rotation_chart(df: pd.DataFrame, last_n_dates: int = 30) -> rx.Component:
    pivot = market.sector_volume_rotation(df, last_n_dates)
    fig = _sector_heatmap(pivot, JADE_SCALE)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def sector_returns_heatmap_chart(
        df: pd.DataFrame, weighting: str = "equal", timestamp: int | str = 1, last_n_dates: int = 30
    ) -> rx.Component:
    pivot, _label = market.sector_returns_heatmap(df, weighting, timestamp, last_n_dates)
    fig = _sector_heatmap(pivot, DIVERGING_SCALE, zmid=0)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")
