"""Health and Smoke historical view."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.charts.figures import schedule_counts_timeline, schedule_status_heatmap
from dashboard.services.data_service import health_smoke_history, schedule_filters

st.title("Health History")
frame = health_smoke_history(schedule_filters())

if frame.empty:
    st.info("Sin histórico para Health [Main] o Smoke [Main].")
else:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Ejecuciones", len(frame))
    c2.metric("Passed", int(frame["passed_count"].sum()))
    c3.metric("Failed", int(frame["failed_count"].sum()))
    c4.metric("Skipped", int(frame["skipped_count"].sum()))
    st.plotly_chart(schedule_counts_timeline(frame), use_container_width=True)
    st.plotly_chart(px.bar(frame, x="execution_date", y=["passed_count", "failed_count", "skipped_count"], color="schedule_name", title="Resumen histórico"), use_container_width=True)
    st.plotly_chart(schedule_status_heatmap(frame), use_container_width=True)
    weekly = frame.copy()
    weekly["week"] = weekly["execution_date"].astype("datetime64[ns]").dt.to_period("W").astype(str)
    weekly_avg = weekly.groupby(["week", "schedule_name"], as_index=False)[["passed_count", "failed_count", "skipped_count"]].mean()
    st.plotly_chart(px.line(weekly_avg, x="week", y="failed_count", color="schedule_name", markers=True, title="Promedio semanal de fallos"), use_container_width=True)
    st.dataframe(frame, use_container_width=True, hide_index=True)
