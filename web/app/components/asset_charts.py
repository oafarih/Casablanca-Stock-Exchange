import pandas as pd
import plotly.graph_objects as go
import reflex as rx

from app import styles
from app.analytics import asset
from app.components.chart_theme import themed


def _line(dates, values, color: str = styles.BRASS) -> go.Figure:
    fig = go.Figure(go.Scatter(x=dates, y=values, mode="lines", line={"color": color, "width": 2}))
    return themed(fig, height=300)


def volume_profile_chart(df_orders: pd.DataFrame, asset_name: str, start_date, n_bins: int = 10) -> rx.Component:
    data = asset.volume_profile(df_orders, asset_name, start_date, n_bins)
    fig = go.Figure(
        go.Bar(
            x=data["quantity_mad"], y=data["price_bin"], orientation="h",
            marker={"color": styles.BRASS},
        )
    )
    themed(fig, height=360)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def cumulative_returns_chart(df: pd.DataFrame, symbol: str, start_date) -> rx.Component:
    data = asset.cumulative_returns(df, symbol, start_date)
    last = data["cumulative_return"].iloc[-1] if len(data) else 0
    color = styles.JADE if last >= 0 else styles.RUST
    fig = _line(data["date"], data["cumulative_return"] * 100, color)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def drawdown_chart(df: pd.DataFrame, symbol: str, start_date) -> rx.Component:
    data = asset.drawdown(df, symbol, start_date)
    fig = go.Figure(
        go.Scatter(
            x=data["date"], y=data["drawdown"] * 100, mode="lines", fill="tozeroy",
            line={"color": styles.RUST, "width": 1}, fillcolor="rgba(166, 69, 59, 0.35)",
        )
    )
    themed(fig, height=280)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def rolling_volatility_chart(df: pd.DataFrame, symbol: str, start_date, window: int = 20) -> rx.Component:
    data = asset.rolling_volatility(df, symbol, start_date, window)
    fig = _line(data["date"], data["volatility"] * 100)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def rolling_turnover_ratio_chart(df: pd.DataFrame, symbol: str, start_date, window: int = 20) -> rx.Component:
    data = asset.rolling_turnover_ratio(df, symbol, start_date, window)
    fig = _line(data["date"], data["turnover_ratio_ma"] * 100)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def market_cap_dominance_chart(df: pd.DataFrame, symbol: str, start_date) -> rx.Component:
    data = asset.market_cap_dominance(df, symbol, start_date)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=data["date"], y=data["market_cap_dominance"] * 100, name="Dominance (%)",
            line={"color": styles.BRASS, "width": 2},
        )
    )
    fig.add_trace(
        go.Scatter(
            x=data["date"], y=data["market_capitalization"] / 1e9, name="Market Cap (B MAD)",
            line={"color": styles.JADE, "width": 1, "dash": "dot"}, yaxis="y2", opacity=0.7,
        )
    )
    fig.update_layout(
        yaxis2={"overlaying": "y", "side": "right", "showgrid": False},
        showlegend=False,
    )
    themed(fig, height=320)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def asset_correlation_chart(df: pd.DataFrame, symbol: str, start_date, top_n: int | None = 10) -> rx.Component:
    corr = asset.asset_correlation(df, symbol, start_date, top_n)
    colors = [styles.JADE if v >= 0 else styles.RUST for v in corr.values]
    fig = go.Figure(go.Bar(x=corr.values, y=corr.index, orientation="h", marker={"color": colors}))
    themed(fig, height=max(280, 24 * len(corr)))
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def rolling_sharpe_ratio_chart(df: pd.DataFrame, symbol: str, start_date, window: int = 20) -> rx.Component:
    data = asset.rolling_sharpe_ratio(df, symbol, start_date, window)
    fig = go.Figure(go.Scatter(x=data["date"], y=data["sharpe"], mode="lines", line={"color": styles.BRASS, "width": 2}))
    fig.add_hline(y=0, line={"color": styles.IVORY_MUTED, "width": 1, "dash": "dash"})
    themed(fig, height=280)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")
