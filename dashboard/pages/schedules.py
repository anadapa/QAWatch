"""Scheduled pipeline summary page."""

from __future__ import annotations

import streamlit as st

from dashboard.services.data_service import latest_schedule_summary, schedule_filters

st.title("Schedules")
frame = latest_schedule_summary(schedule_filters())
if frame.empty:
    st.info("Sin ejecuciones de schedules para los filtros seleccionados.")
else:
    total = len(frame)
    failed = int(frame["ultimo_status"].eq("failed").sum())
    success = int(frame["ultimo_status"].eq("success").sum())
    c1, c2, c3 = st.columns(3)
    c1.metric("Schedules", total)
    c2.metric("Últimos success", success)
    c3.metric("Últimos failed", failed)
    st.dataframe(frame, use_container_width=True, hide_index=True)
