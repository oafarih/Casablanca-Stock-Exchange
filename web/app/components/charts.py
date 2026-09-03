import plotly.graph_objects as go
import reflex as rx

from app import styles
from app.components.chart_theme import themed


def session_gauge() -> rx.Component:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=63,
            number=dict(suffix="%", font=dict(color=styles.IVORY)),
            title=dict(text="Session Progress", font=dict(color=styles.IVORY_MUTED, size=14)),
            gauge=dict(
                axis=dict(range=[0, 100], tickcolor=styles.IVORY_MUTED, tickfont=dict(color=styles.IVORY_MUTED)),
                bar=dict(color=styles.BRASS, thickness=0.5),
                bgcolor=styles.PANEL,
                borderwidth=1,
                bordercolor=styles.HAIRLINE,
                steps=[
                    dict(range=[0, 100], color=styles.PANEL),
                ],
            ),
        )
    )
    themed(fig, height=220)
    return rx.box(rx.plotly(data=fig, width="100%"), width="100%")
