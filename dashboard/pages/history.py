"""Complete scheduled pipeline execution history page."""

from __future__ import annotations

import streamlit as st

from dashboard.charts.figures import schedule_duration_trend
from dashboard.services.data_service import schedule_filters, schedule_history

st.title("History")
frame = schedule_history(schedule_filters())
search = st.text_input("Buscar")
if search and not frame.empty:
    mask = frame.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
    frame = frame[mask]

if frame.empty:
    st.info("Sin histórico para los filtros seleccionados.")
else:
    st.plotly_chart(schedule_duration_trend(frame), use_container_width=True)
    st.dataframe(frame, use_container_width=True, hide_index=True)
