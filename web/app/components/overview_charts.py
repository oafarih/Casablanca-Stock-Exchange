import pandas as pd
import plotly.graph_objects as go
import reflex as rx

from app import styles
from app.analytics import overview
from app.components.chart_theme import DIVERGING_SCALE, themed


def dominance_treemap_chart(df: pd.DataFrame) -> rx.Component:
    data = overview.dominance_snapshot(df)
    fig = go.Figure(
        go.Treemap(
            labels=data["symbol"],
            parents=[""] * len(data),
            values=data["market_capitalization"],
            marker={
                "colors": data["pct_change"] * 100,
                "colorscale": DIVERGING_SCALE,
                "cmid": 0,
                "line": {"color": styles.INK, "width": 2},
            },
            text=data["asset"],
            textinfo="label+text",
            texttemplate="<b>%{label}</b>",
            hovertemplate="<b>%{label}</b><br>%{text}<br>Market cap: %{value:,.0f} MAD<extra></extra>",
        )
    )
    themed(fig, height=420)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")


def breadth_stat(df: pd.DataFrame) -> rx.Component:
    counts = overview.breadth_counts(df)
    return rx.box(
        rx.vstack(
            rx.text("Breadth", font_family=styles.BODY_FONT, size="2", color=styles.IVORY_MUTED),
            rx.hstack(
                rx.vstack(
                    rx.text(str(counts["advancers"]), font_family=styles.MONO_FONT, size="7", weight="bold", color=styles.JADE),
                    rx.text("Advancers", font_family=styles.BODY_FONT, size="1", color=styles.IVORY_MUTED),
                    spacing="0",
                    align_items="center",
                ),
                rx.vstack(
                    rx.text(str(counts["decliners"]), font_family=styles.MONO_FONT, size="7", weight="bold", color=styles.RUST),
                    rx.text("Decliners", font_family=styles.BODY_FONT, size="1", color=styles.IVORY_MUTED),
                    spacing="0",
                    align_items="center",
                ),
                spacing="6",
                justify="center",
                width="100%",
                padding_top="0.5em",
            ),
            spacing="2",
            align_items="stretch",
        ),
        background_color=styles.PANEL,
        border=f"1px solid {styles.HAIRLINE}",
        border_radius="2px",
        padding="1.25em 1.5em",
        width="100%",
        height="100%",
    )


def _movers_row(symbol: str, asset: str, pct_change: float) -> rx.Component:
    color = styles.JADE if pct_change >= 0 else styles.RUST
    arrow = "▲" if pct_change >= 0 else "▼"
    return rx.hstack(
        rx.text(symbol, font_family=styles.MONO_FONT, weight="bold", color=styles.IVORY, width="4em"),
        rx.text(asset, font_family=styles.BODY_FONT, size="2", color=styles.IVORY_MUTED, overflow="hidden", white_space="nowrap", text_overflow="ellipsis"),
        rx.spacer(),
        rx.text(f"{arrow} {abs(pct_change) * 100:.2f}%", font_family=styles.MONO_FONT, color=color, white_space="nowrap"),
        width="100%",
        padding_y="0.35em",
        border_bottom=f"1px solid {styles.HAIRLINE}",
    )


def movers_table(df: pd.DataFrame, title: str, gainers: bool, n: int = 5) -> rx.Component:
    top_gainers, top_losers = overview.top_movers(df, n)
    rows_df = top_gainers if gainers else top_losers
    rows = [_movers_row(r.symbol, r.asset, r.pct_change) for r in rows_df.itertuples()]
    return rx.box(
        rx.vstack(
            rx.text(title, font_family=styles.BODY_FONT, size="2", color=styles.IVORY_MUTED),
            rx.box(height="0.5em"),
            *rows,
            spacing="0",
            align_items="stretch",
        ),
        background_color=styles.PANEL,
        border=f"1px solid {styles.HAIRLINE}",
        border_radius="2px",
        padding="1.25em 1.5em",
        width="100%",
        height="100%",
    )
