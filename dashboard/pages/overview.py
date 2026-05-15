"""Overview page."""

from __future__ import annotations

import streamlit as st

from dashboard.charts.figures import status_pie, weekly_trend
from dashboard.components.kpis import render_pipeline_kpis
from dashboard.services.data_service import current_filters, jobs, pipelines

st.title("Overview")
filters = current_filters()
pipeline_frame = pipelines(filters)
job_frame = jobs(filters)
render_pipeline_kpis(pipeline_frame)
st.metric("Failed jobs", int(job_frame["status"].eq("failed").sum()) if not job_frame.empty else 0)
c1, c2 = st.columns(2)
c1.plotly_chart(status_pie(pipeline_frame), use_container_width=True)
c2.plotly_chart(weekly_trend(pipeline_frame), use_container_width=True)

