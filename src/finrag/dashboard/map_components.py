"""Streamlit building blocks for the Embedding map page."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from finrag.config import get_settings
from finrag.dashboard import map_chart
from finrag.dashboard.data import load_map_points
from finrag.db.connection import connect
from finrag.embeddings import Embedder
from finrag.search.filters import SearchFilters
from finrag.search.retrieval import SearchResult, search
from finrag.search.snippets import snippet

COLOR_BY_FIELDS = {"Company": "ticker", "Section": "section"}
DEFAULT_HIGHLIGHTS = {
    "Company": ["AAPL", "NVDA", "TSLA"],
    "Section": ["Risk Factors", "Management's Discussion and Analysis", "Financial Statements"],
}
MAX_HIGHLIGHTS = 3
N_RESULTS = 8
SAMPLE_SEED = 7


@dataclass(frozen=True)
class MapControls:
    color_by: str
    highlighted: list[str]
    tickers: list[str]
    forms: list[str]
    max_points: int


# ---------- cached resources ----------

@st.cache_data(ttl=600)
def cached_map_points() -> pd.DataFrame:
    return load_map_points()


@st.cache_resource
def cached_embedder() -> Embedder:
    # cache_resource: load the model once and share it, instead of once per click.
    return Embedder(cache_dir=get_settings().data_dir / "models")


def current_theme() -> str:
    theme = getattr(st.context, "theme", None)
    if theme is not None and theme.type == "dark":
        return "dark"
    return "light"


# ---------- sidebar ----------

def map_controls(points: pd.DataFrame) -> MapControls:
    with st.sidebar:
        st.title("Embedding map")
        color_by = st.radio("Colour by", list(COLOR_BY_FIELDS), horizontal=True)

        field = COLOR_BY_FIELDS[color_by]
        options = list(points[field].value_counts().index)   # most common first
        defaults = []
        for value in DEFAULT_HIGHLIGHTS[color_by]:
            if value in options:
                defaults.append(value)
        highlighted = st.multiselect(
            f"Highlight up to {MAX_HIGHLIGHTS}", options, default=defaults,
            max_selections=MAX_HIGHLIGHTS,
        )

        all_tickers = sorted(points["ticker"].unique())
        tickers = st.multiselect("Companies", all_tickers, default=all_tickers)
        all_forms = sorted(points["form"].unique())
        forms = st.multiselect("Forms", all_forms, default=all_forms)

        total = len(points)
        max_points = st.slider(
            "Dots shown", min_value=min(2000, total), max_value=total,
            value=min(12000, total), step=1000,
            help="Fewer dots draw faster. Search results are always shown.",
        )

    return MapControls(color_by, highlighted, tickers, forms, max_points)


# ---------- data for the chart ----------

def visible_points(points: pd.DataFrame, controls: MapControls, keep_ids: set[int]) -> pd.DataFrame:
    """Apply the filters, take a random sample, and set each dot's colour group."""
    mask = points["ticker"].isin(controls.tickers) & points["form"].isin(controls.forms)
    view = points[mask]

    if len(view) > controls.max_points:
        sample = view.sample(n=controls.max_points, random_state=SAMPLE_SEED)
        must_keep = view[view["chunk_id"].isin(keep_ids)]
        view = pd.concat([sample, must_keep]).drop_duplicates("chunk_id")

    view = view.copy()
    field = COLOR_BY_FIELDS[controls.color_by]
    view["group"] = view[field].where(view[field].isin(controls.highlighted), map_chart.OTHER_LABEL)
    return view


def run_search(query: str, controls: MapControls) -> list[SearchResult]:
    filters = SearchFilters(tickers=controls.tickers, forms=controls.forms)
    with connect(autocommit=True) as conn:
        return search(conn, cached_embedder(), query, filters, limit=N_RESULTS)


def results_on_map(results: list[SearchResult], points: pd.DataFrame) -> pd.DataFrame:
    rows = []
    positions = points.set_index("chunk_id")
    for rank, result in enumerate(results, start=1):
        if result.chunk_id not in positions.index:
            continue   # chunk added after the map was built
        rows.append({
            "x": positions.at[result.chunk_id, "x"],
            "y": positions.at[result.chunk_id, "y"],
            "rank": rank,
            "citation": result.citation,
        })
    return pd.DataFrame(rows, columns=["x", "y", "rank", "citation"])


def question_position(results_df: pd.DataFrame) -> tuple[float, float] | None:
    """Place the question at the centre of its results.

    UMAP cannot place a new point without being re-run, so this is an
    approximation: the question sits among the chunks that answer it.
    """
    if results_df.empty:
        return None
    return float(results_df["x"].mean()), float(results_df["y"].mean())


# ---------- page sections ----------

def chart(view: pd.DataFrame, controls: MapControls, results_df: pd.DataFrame) -> None:
    figure = map_chart.embedding_map(
        view,
        controls.highlighted,
        results_df,
        question_position(results_df),
        theme=current_theme(),
    )
    st.altair_chart(figure, width="stretch")
    st.caption(
        f"{len(view):,} chunks shown. Each dot is one chunk; dots that are close "
        "have similar meaning. The 2D layout is an approximation of the real "
        "384-number space, and the axes have no meaning. Scroll to zoom, drag to move."
    )


def results_list(results: list[SearchResult], query: str) -> None:
    if not results:
        return
    st.subheader("Closest chunks")
    for rank, result in enumerate(results, start=1):
        found_by = []
        if result.vector_rank is not None:
            found_by.append(f"vector #{result.vector_rank}")
        if result.keyword_rank is not None:
            found_by.append(f"keyword #{result.keyword_rank}")
        st.markdown(f"**{rank}. {result.citation}**  \nfound by: {', '.join(found_by)}")
        st.caption(snippet(result.text, query))