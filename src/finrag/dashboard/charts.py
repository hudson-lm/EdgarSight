from __future__ import annotations

import altair as alt
import pandas as pd

# Single-series charts use one blue. Multi-series charts use the first slots of a colour-blind-checked palette, always in the same order, so a series keeps its colour no matter which company is selected.
BLUE = "#2a78d6"
MARGIN_SERIES = {
    "gross_margin": ("Gross margin", "#2a78d6"),
    "operating_margin": ("Operating margin", "#eb6834"),
    "net_margin": ("Net margin", "#1baf7a"),
}

CHART_HEIGHT = 280
FISCAL_YEAR_AXIS = alt.X("fy:O", title="Fiscal year", axis=alt.Axis(labelAngle=0))


def bar_chart(df: pd.DataFrame, column: str, title: str) -> alt.Chart:
    """Bars in USD billions for one concept. Expects df indexed by fiscal year."""
    data = df[[column]].dropna().reset_index()
    data["billions"] = data[column] / 1e9

    return (
        alt.Chart(data, title=title)
        .mark_bar(color=BLUE, cornerRadiusEnd=4)
        .encode(
            x=FISCAL_YEAR_AXIS,
            y=alt.Y("billions:Q", title="USD billions"),
            tooltip=[
                alt.Tooltip("fy:O", title="Fiscal year"),
                alt.Tooltip("billions:Q", title="USD billions", format=",.2f"),
            ],
        )
        .properties(height=CHART_HEIGHT)
    )


def margin_chart(df: pd.DataFrame) -> alt.Chart:
    """Gross, operating and net margin as lines, in % of revenue."""
    labels = {col: label for col, (label, _) in MARGIN_SERIES.items()}
    data = (
        df[list(MARGIN_SERIES)]
        .rename(columns=labels)
        .reset_index()
        .melt(id_vars="fy", var_name="metric", value_name="margin")
        .dropna()
    )

    color = alt.Color(
        "metric:N",
        title=None,
        scale=alt.Scale(
            domain=[label for label, _ in MARGIN_SERIES.values()],
            range=[hex_ for _, hex_ in MARGIN_SERIES.values()],
        ),
        legend=alt.Legend(orient="top"),
    )

    return (
        alt.Chart(data, title="Margins")
        .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=64, filled=True))
        .encode(
            x=FISCAL_YEAR_AXIS,
            y=alt.Y("margin:Q", title="% of revenue", axis=alt.Axis(format="%")),
            color=color,
            tooltip=[
                alt.Tooltip("fy:O", title="Fiscal year"),
                alt.Tooltip("metric:N", title="Metric"),
                alt.Tooltip("margin:Q", title="Value", format=".1%"),
            ],
        )
        .properties(height=CHART_HEIGHT)
    )