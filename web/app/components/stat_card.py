import reflex as rx

from app import styles


def stat_card(
        label: str,
        value: str,
        change: str,
        is_up: bool,
        sublabel: str = "",
    ) -> rx.Component:
    change_color = styles.JADE if is_up else styles.RUST
    arrow = "▲" if is_up else "▼"
    return rx.box(
        rx.vstack(
            rx.text(
                label,
                font_family=styles.BODY_FONT,
                size="2",
                color=styles.IVORY_MUTED,
                letter_spacing="0.02em",
            ),
            rx.text(
                value,
                font_family=styles.MONO_FONT,
                size="8",
                weight="bold",
                color=styles.IVORY,
                line_height="1.1",
            ),
            rx.hstack(
                rx.text(
                    f"{arrow} {change}",
                    font_family=styles.MONO_FONT,
                    color=change_color,
                    size="3",
                ),
                rx.text(
                    sublabel,
                    font_family=styles.BODY_FONT,
                    color=styles.IVORY_MUTED,
                    size="2",
                ),
                spacing="2",
            ),
            spacing="1",
            align_items="start",
        ),
        background_color=styles.PANEL,
        border=f"1px solid {styles.HAIRLINE}",
        border_radius="2px",
        padding="1.25em 1.5em",
        width="100%",
    )
