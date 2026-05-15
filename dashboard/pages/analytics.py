"""Analytics and DORA page."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.services.data_service import current_filters, dora_metrics, pipelines

st.title("Analytics")
filters = current_filters()
metrics = dora_metrics(filters)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Deployment frequency", metrics["deployment_frequency"])
c2.metric("Lead time", f"{metrics['lead_time_hours']}h")
c3.metric("Change failure rate", f"{metrics['change_failure_rate']}%")
c4.metric("MTTR", f"{metrics['mttr_hours']}h")

frame = pipelines(filters)
if frame.empty:
    st.info("Sin datos para analizar.")
else:
    frame["day"] = frame["created_at"].astype("datetime64[ns]").dt.date
    daily = frame.groupby(["day", "status"], as_index=False).size()
    st.plotly_chart(px.area(daily, x="day", y="size", color="status", title="Volumen diario por estado"), use_container_width=True)
    coverage = frame.dropna(subset=["coverage"])
    st.plotly_chart(px.line(coverage, x="created_at", y="coverage", color="path_with_namespace", title="Evolución de coverage"), use_container_width=True)

