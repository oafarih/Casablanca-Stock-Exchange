import plotly.graph_objects as go

from app import styles


def themed(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        paper_bgcolor=styles.INK,
        plot_bgcolor=styles.INK,
        font={"family": "IBM Plex Mono, monospace", "color": styles.IVORY, "size": 13},
        margin={"t": 10, "l": 10, "r": 10, "b": 10},
        height=height,
    )
    return fig


DIVERGING_SCALE = [[0, styles.RUST], [0.5, styles.PANEL], [1, styles.JADE]]

BRASS_SCALE = [[0, styles.PANEL], [1, styles.BRASS]]
JADE_SCALE = [[0, styles.PANEL], [1, styles.JADE]]
