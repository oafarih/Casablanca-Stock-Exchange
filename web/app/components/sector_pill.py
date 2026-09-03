import reflex as rx

from app import styles


def sector_pill(sector: str) -> rx.Component:
    color = styles.SECTOR_COLORS.get(sector, styles.IVORY_MUTED)
    return rx.box(
        rx.hstack(
            rx.box(
                width="0.5em",
                height="0.5em",
                background_color=color,
                border_radius="1px",
            ),
            rx.text(
                sector,
                font_family=styles.BODY_FONT,
                size="2",
                color=styles.IVORY,
            ),
            spacing="2",
            align_items="center",
        ),
        border=f"1px solid {color}",
        border_radius="2px",
        padding="0.35em 0.75em",
        display="inline-block",
    )


def sector_pill_row() -> rx.Component:
    return rx.hstack(
        *[sector_pill(sector) for sector in styles.SECTOR_COLORS],
        spacing="2",
        wrap="wrap",
    )
