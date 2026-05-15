"""Failures page."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.services.data_service import current_filters, failures

st.title("Failures")
frame = failures(current_filters())
if frame.empty:
    st.info("Sin fallas registradas.")
else:
    frequent = frame.groupby("failure_reason", as_index=False).size().sort_values("size", ascending=False).head(20)
    st.plotly_chart(px.bar(frequent, x="failure_reason", y="size", title="Errores frecuentes"), use_container_width=True)
    st.dataframe(frame, use_container_width=True, hide_index=True)
    selected = st.selectbox("Log resumido", frame["job_name"].astype(str).tolist())
    row = frame[frame["job_name"].astype(str).eq(selected)].head(1)
    if not row.empty:
        st.code(row.iloc[0].get("log_summary") or "Sin log resumido")

