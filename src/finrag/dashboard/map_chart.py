"""The embedding map: one dot per chunk, plus search results and the question."""
from __future__ import annotations

import altair as alt
import pandas as pd

# ~37,000 dots is more than Altair allows by default (5,000).
alt.data_transformers.disable_max_rows()

# A scatter plot can only tell 3 colours apart reliably (checked for colour
# blindness), so at most 3 groups get a colour and everything else is grey.
HIGHLIGHT_COLORS = {
    "light": ["#2a78d6", "#eb6834", "#1baf7a"],
    "dark": ["#3987e5", "#d95926", "#199e70"],
}
OTHER_COLOR = {"light": "#cfcec8", "dark": "#4a4a46"}
INK_COLOR = {"light": "#1a1a19", "dark": "#f0efec"}   # results and the question
OTHER_LABEL = "Other"

POINT_TOOLTIP = [
    alt.Tooltip("ticker:N", title="Company"),
    alt.Tooltip("form:N", title="Form"),
    alt.Tooltip("filing_date:T", title="Filed", format="%d %b %Y"),
    alt.Tooltip("section:N", title="Section"),
    alt.Tooltip("preview:N", title="Text"),
]


def _no_axis(field: str) -> alt.X | alt.Y:
    # UMAP axes have no meaning (only distances between dots do), so hide them.
    if field == "x":
        return alt.X("x:Q", axis=None, scale=alt.Scale(zero=False))
    return alt.Y("y:Q", axis=None, scale=alt.Scale(zero=False))


def embedding_map(
    points: pd.DataFrame,
    highlighted: list[str],
    results: pd.DataFrame,
    query_xy: tuple[float, float] | None,
    theme: str = "light",
    height: int = 620,
) -> alt.LayerChart:
    """points needs columns x, y, group (a highlighted value or "Other") and the tooltip fields.
    results needs x, y, rank, citation. query_xy is where the question sits."""
    colors = HIGHLIGHT_COLORS[theme][: len(highlighted)]
    color_scale = alt.Scale(
        domain=[*highlighted, OTHER_LABEL],
        range=[*colors, OTHER_COLOR[theme]],
    )
    color = alt.Color(
        "group:N", scale=color_scale, title=None,
        legend=alt.Legend(orient="top", symbolOpacity=1),   # legend dots at full colour
    )

    # Grey dots first, so the coloured ones are drawn on top of them.
    other = points[points["group"] == OTHER_LABEL]
    coloured = points[points["group"] != OTHER_LABEL]

    other_layer = (
        alt.Chart(other)
        .mark_circle(size=10, opacity=0.35)
        .encode(x=_no_axis("x"), y=_no_axis("y"), color=color, tooltip=POINT_TOOLTIP)
    )
    coloured_layer = (
        alt.Chart(coloured)
        .mark_circle(size=16, opacity=0.85)
        .encode(x=_no_axis("x"), y=_no_axis("y"), color=color, tooltip=POINT_TOOLTIP)
    )
    layers = [other_layer, coloured_layer]

    if not results.empty:
        ink = INK_COLOR[theme]
        rings = (
            alt.Chart(results)
            .mark_circle(size=160, filled=False, stroke=ink, strokeWidth=2)
            .encode(
                x=_no_axis("x"),
                y=_no_axis("y"),
                tooltip=[alt.Tooltip("rank:O", title="Result"), alt.Tooltip("citation:N", title="Source")],
            )
        )
        numbers = (
            alt.Chart(results)
            .mark_text(dx=11, dy=-11, fontSize=12, fontWeight="bold", color=ink)
            .encode(x=_no_axis("x"), y=_no_axis("y"), text="rank:O")
        )
        layers.extend([rings, numbers])

    if query_xy is not None:
        ink = INK_COLOR[theme]
        question = pd.DataFrame([{"x": query_xy[0], "y": query_xy[1], "label": "Your question"}])
        marker = (
            alt.Chart(question)
            .mark_point(shape="diamond", size=320, filled=True, color=ink)
            .encode(x=_no_axis("x"), y=_no_axis("y"))
        )
        label = (
            alt.Chart(question)
            .mark_text(dy=-20, fontSize=13, fontWeight="bold", color=ink)
            .encode(x=_no_axis("x"), y=_no_axis("y"), text="label:N")
        )
        layers.extend([marker, label])

    return (
        alt.layer(*layers)
        .properties(height=height)
        .configure_view(strokeWidth=0)
        .interactive()   # scroll to zoom, drag to pan
    )