"""Embedding map page. Streamlit lists every file in app/pages/ in the sidebar."""
from __future__ import annotations

import streamlit as st

from finrag.dashboard import map_components as ui

st.set_page_config(page_title="EdgarSight · Embedding map", layout="wide")

points = ui.cached_map_points()
if points.empty:
    st.info("No map yet. Run:  python -m finrag.viz.build_map")
    st.stop()

controls = ui.map_controls(points)

st.header("Embedding map")
query = st.text_input(
    "Ask a question to see where it lands",
    placeholder="e.g. supply chain risks in China",
)

results = []
if query:
    results = ui.run_search(query, controls)

keep_ids = set()
for result in results:
    keep_ids.add(result.chunk_id)

view = ui.visible_points(points, controls, keep_ids)
results_df = ui.results_on_map(results, points)

ui.chart(view, controls, results_df)
ui.results_list(results, query)