"""Historical schedule comparisons page."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.charts.figures import schedule_counts_timeline, schedule_status_heatmap
from dashboard.services.data_service import schedule_comparisons, schedule_filters, schedule_history

st.title("Comparisons")
filters = schedule_filters()
history = schedule_history(filters)
comparisons = schedule_comparisons(filters)

if comparisons.empty:
    st.info("Sin ejecuciones suficientes para comparar.")
else:
    regressions = int((comparisons["fail_delta"].fillna(0) > 0).sum())
    improved = int((comparisons["fail_delta"].fillna(0) < 0).sum())
    stable = int((comparisons["fail_delta"].fillna(0) == 0).sum())
    c1, c2, c3 = st.columns(3)
    c1.metric("Regresiones", regressions)
    c2.metric("Mejoras", improved)
    c3.metric("Estables", stable)
    st.plotly_chart(px.bar(comparisons, x="schedule_name", y="fail_delta", color="current_status", title="Actual vs anterior"), use_container_width=True)
    st.plotly_chart(schedule_counts_timeline(history), use_container_width=True)
    st.plotly_chart(schedule_status_heatmap(history), use_container_width=True)
    st.dataframe(comparisons, use_container_width=True, hide_index=True)
