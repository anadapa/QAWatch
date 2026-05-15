"""Pipelines page."""

from __future__ import annotations

import streamlit as st

from dashboard.charts.figures import duration_by_project, status_pie, weekly_trend
from dashboard.services.data_service import current_filters, pipelines

st.title("Pipelines")
frame = pipelines(current_filters())
search = st.text_input("Buscar")
if search and not frame.empty:
    mask = frame.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
    frame = frame[mask]
c1, c2 = st.columns(2)
c1.plotly_chart(status_pie(frame), use_container_width=True)
c2.plotly_chart(duration_by_project(frame), use_container_width=True)
st.plotly_chart(weekly_trend(frame), use_container_width=True)
st.dataframe(frame, use_container_width=True, hide_index=True)

