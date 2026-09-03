import reflex as rx

from app import styles
from app.analytics.overview import daily_volume_snapshot, market_cap_snapshot
from app.components.market_charts import (
    index_candlestick_chart,
    market_cap_evolution_chart,
    market_daily_volume_chart,
)
from app.components.stat_card import stat_card
from app.data import FACT_INDEX, FACT_MARKET


def _format_mad(value: float) -> str:
    if abs(value) >= 1e12:
        return f"{value / 1e12:.2f} T MAD"
    if abs(value) >= 1e9:
        return f"{value / 1e9:.2f} B MAD"
    if abs(value) >= 1e6:
        return f"{value / 1e6:.1f} M MAD"
    return f"{value:,.0f} MAD"


def _section_label(text: str) -> rx.Component:
    return rx.text(
        text,
        font_family=styles.DISPLAY_FONT,
        size="3",
        weight="medium",
        color=styles.IVORY_MUTED,
    )


def _panel(*children, **props) -> rx.Component:
    return rx.box(
        *children,
        background_color=styles.PANEL,
        border=f"1px solid {styles.HAIRLINE}",
        border_radius="2px",
        padding="1.25em 1.5em",
        **props,
    )


def index() -> rx.Component:
    market_cap, market_cap_change = market_cap_snapshot(FACT_MARKET)
    daily_volume, daily_volume_change = daily_volume_snapshot(FACT_MARKET)

    return rx.box(
        rx.box(
            rx.vstack(
                rx.hstack(
                    rx.text(
                        "Casablanca Stock Exchange",
                        font_family=styles.DISPLAY_FONT,
                        size="6",
                        weight="bold",
                        letter_spacing="0.03em",
                        color=styles.IVORY,
                    ),
                    align_items="center",
                    padding_top="2em",
                    padding_bottom="1.5em",
                ),
                rx.grid(
                    stat_card("MASI", "12,834.20", "0.42%", True, "vs. yesterday's close"),
                    stat_card(
                        "Market Capitalization",
                        _format_mad(market_cap),
                        f"{abs(market_cap_change):.2f}%",
                        market_cap_change >= 0,
                        "vs. yesterday's close",
                    ),
                    stat_card(
                        "Daily Volume",
                        _format_mad(daily_volume),
                        f"{abs(daily_volume_change):.2f}%",
                        daily_volume_change >= 0,
                        "vs. yesterday's close",
                    ),
                    columns="3",
                    spacing="4",
                    width="100%",
                ),
                rx.box(height="2.5em"),
                _section_label("MASI"),
                rx.box(height="0.75em"),
                _panel(index_candlestick_chart(FACT_INDEX), width="100%"),
                rx.box(height="1.5em"),
                _section_label("Market Capitalization"),
                rx.box(height="0.75em"),
                _panel(market_cap_evolution_chart(FACT_MARKET), width="100%"),
                rx.box(height="1.5em"),
                _section_label("Daily Volume"),
                rx.box(height="0.75em"),
                _panel(market_daily_volume_chart(FACT_MARKET), width="100%"),
                rx.box(height="3em"),
                spacing="0",
                align_items="stretch",
                width="100%",
                max_width="72em",
                margin="0 auto",
                padding_x="2em",
            ),
            width="100%",
        ),
        min_height="100vh",
        width="100%",
        background_color=styles.INK,
    )


app = rx.App(
    style=styles.BASE_STYLE,
    stylesheets=[styles.GOOGLE_FONTS_URL, "/app.css"],
)
app.add_page(index, title="Casablanca Stock Exchange")
