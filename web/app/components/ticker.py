import plotly.graph_objects as go
import reflex as rx

from app import styles
from app.analytics.indices import index_snapshot
from app.data import FACT_INDEX


def _sparkline(history: list[float], color: str) -> rx.Component:
    fig = go.Figure(
        go.Scatter(y=history, mode="lines", line={"color": color, "width": 1.5})
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin={"t": 2, "l": 2, "r": 2, "b": 2},
        height=28,
        width=64,
        xaxis={"visible": False},
        yaxis={"visible": False},
        showlegend=False,
    )
    return rx.plotly(data=fig, config={"staticPlot": True})


def _tick_item(symbol: str, level: float, change: float, history: list[float]) -> rx.Component:
    is_up = change >= 0
    color = styles.JADE if is_up else styles.RUST
    arrow = "▲" if is_up else "▼"
    return rx.hstack(
        rx.text(symbol, font_family=styles.MONO_FONT, weight="bold", color=styles.IVORY),
        rx.text(f"{level:,.2f}", font_family=styles.MONO_FONT, color=styles.IVORY_MUTED),
        rx.text(f"{arrow} {abs(change):.2f}%", font_family=styles.MONO_FONT, color=color),
        _sparkline(history, color),
        spacing="2",
        align_items="center",
        padding_x="1.5em",
        white_space="nowrap",
    )


def ticker_tape() -> rx.Component:
    snapshot = index_snapshot(FACT_INDEX)
    items = [
        _tick_item(row.symbol, row.close, row.pct_change, row.history)
        for row in snapshot.itertuples()
    ]
    return rx.box(
        rx.box(
            rx.hstack(*items, *items, spacing="0"),
            class_name="ticker-track",
            display="inline-flex",
        ),
        width="100%",
        overflow="hidden",
        background_color=styles.PANEL,
        border_top=f"1px solid {styles.HAIRLINE}",
        border_bottom=f"1px solid {styles.HAIRLINE}",
        padding_y="0.6em",
    )
