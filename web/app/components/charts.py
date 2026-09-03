import plotly.graph_objects as go
import reflex as rx

from app import styles
from app.components.chart_theme import themed


def session_gauge() -> rx.Component:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=63,
            number={"suffix": "%", "font": {"color": styles.IVORY}},
            title={"text": "Session Progress", "font": {"color": styles.IVORY_MUTED, "size": 14}},
            gauge={
                "axis": {"range": [0, 100], "tickcolor": styles.IVORY_MUTED, "tickfont": {"color": styles.IVORY_MUTED}},
                "bar": {"color": styles.BRASS, "thickness": 0.5},
                "bgcolor": styles.PANEL,
                "borderwidth": 1,
                "bordercolor": styles.HAIRLINE,
                "steps": [
                    {"range": [0, 100], "color": styles.PANEL},
                ],
            },
        )
    )
    themed(fig, height=220)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")
