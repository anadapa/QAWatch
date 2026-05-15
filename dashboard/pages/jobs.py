"""Jobs page."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.charts.figures import heatmap_jobs
from dashboard.services.data_service import current_filters, jobs

st.title("Jobs")
frame = jobs(current_filters())
if frame.empty:
    st.info("Sin jobs para los filtros seleccionados.")
else:
    slow = frame.sort_values("duration", ascending=False).head(20)
    failed = frame[frame["status"].eq("failed")]
    stage_avg = frame.groupby("stage", as_index=False)["duration"].mean()
    c1, c2 = st.columns(2)
    c1.plotly_chart(px.bar(slow, x="name", y="duration", color="stage", title="Jobs más lentos"), use_container_width=True)
    c2.plotly_chart(px.bar(stage_avg, x="stage", y="duration", title="Tiempo promedio por stage"), use_container_width=True)
    st.plotly_chart(heatmap_jobs(frame), use_container_width=True)
    st.subheader("Jobs fallidos")
    st.dataframe(failed, use_container_width=True, hide_index=True)

