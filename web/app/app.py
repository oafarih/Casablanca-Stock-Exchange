import reflex as rx

from app import styles
from app.analytics.indices import index_snapshot
from app.analytics.overview import daily_volume_snapshot, market_cap_snapshot
from app.components.stat_card import stat_card
from app.data import FACT_INDEX, FACT_MARKET
from app.state import MA_WINDOW_OPTIONS, RANGE_OPTIONS, DashboardState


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


def _range_chip(key: str) -> rx.Component:
    is_active = DashboardState.range_key == key
    return rx.box(
        rx.text(
            key,
            font_family=styles.MONO_FONT,
            size="2",
            weight="medium",
            color=rx.cond(is_active, styles.INK, styles.IVORY_MUTED),
        ),
        on_click=DashboardState.set_range(key),
        background_color=rx.cond(is_active, styles.BRASS, "transparent"),
        border=f"1px solid {styles.BRASS}",
        border_radius="2px",
        padding="0.35em 0.9em",
        cursor="pointer",
    )


def _range_selector() -> rx.Component:
    return rx.hstack(
        *[_range_chip(key) for key in RANGE_OPTIONS],
        spacing="2",
    )


def _ma_window_chip(window: int) -> rx.Component:
    is_active = DashboardState.ma_window == window
    return rx.box(
        rx.text(
            f"{window}D",
            font_family=styles.MONO_FONT,
            size="2",
            weight="medium",
            color=rx.cond(is_active, styles.INK, styles.IVORY_MUTED),
        ),
        on_click=DashboardState.set_ma_window(window),
        background_color=rx.cond(is_active, styles.BRASS, "transparent"),
        border=f"1px solid {styles.BRASS}",
        border_radius="2px",
        padding="0.35em 0.9em",
        cursor="pointer",
    )


def _ma_window_selector() -> rx.Component:
    return rx.hstack(
        rx.text(
            "Moving Average Window",
            font_family=styles.BODY_FONT,
            size="2",
            color=styles.IVORY_MUTED,
        ),
        *[_ma_window_chip(window) for window in MA_WINDOW_OPTIONS],
        spacing="2",
        align_items="center",
    )


def index() -> rx.Component:
    market_cap, market_cap_change = market_cap_snapshot(FACT_MARKET)
    daily_volume, daily_volume_change = daily_volume_snapshot(FACT_MARKET)
    masi = index_snapshot(FACT_INDEX).set_index("symbol").loc["MASI"]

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
                    justify="center",
                    width="100%",
                    padding_top="2em",
                    padding_bottom="1.5em",
                ),
                rx.grid(
                    stat_card(
                        "MASI",
                        f"{masi['close']:,.2f}",
                        f"{abs(masi['pct_change']):.2f}%",
                        masi["pct_change"] >= 0,
                        "vs. yesterday",
                    ),
                    stat_card(
                        "Market Capitalization",
                        _format_mad(market_cap),
                        f"{abs(market_cap_change):.2f}%",
                        market_cap_change >= 0,
                        "vs. yesterday",
                    ),
                    stat_card(
                        "Daily Volume",
                        _format_mad(daily_volume),
                        f"{abs(daily_volume_change):.2f}%",
                        daily_volume_change >= 0,
                        "vs. yesterday",
                    ),
                    columns="3",
                    spacing="4",
                    width="100%",
                ),
                rx.box(height="2.5em"),
                _range_selector(),
                rx.box(height="1em"),
                _ma_window_selector(),
                rx.box(height="1.5em"),
                _section_label("MASI Daily Candlestick"),
                rx.box(height="0.75em"),
                _panel(rx.plotly(data=DashboardState.index_candlestick_fig, width="100%"), width="100%"),
                rx.box(height="1.5em"),
                _section_label("Market Capitalization Evolution"),
                rx.box(height="0.75em"),
                _panel(rx.plotly(data=DashboardState.market_cap_fig, width="100%"), width="100%"),
                rx.box(height="1.5em"),
                _section_label("Daily Volume"),
                rx.box(height="0.75em"),
                _panel(rx.plotly(data=DashboardState.daily_volume_fig, width="100%"), width="100%"),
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
