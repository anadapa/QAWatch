"""Failed tests extracted from HtmlReport artifacts."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from dashboard.services.data_service import schedule_filters, test_failures

st.title("Test Failures")
frame = test_failures(schedule_filters())
search = st.text_input("Buscar")
if search and not frame.empty:
    mask = frame.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
    frame = frame[mask]

if frame.empty:
    st.info("Sin tests fallidos para los filtros seleccionados.")
else:
    frequent = frame.groupby(["schedule_name", "test_name"], as_index=False).size().sort_values("size", ascending=False).head(30)
    st.plotly_chart(px.bar(frequent, x="test_name", y="size", color="schedule_name", title="Tests fallidos frecuentes"), use_container_width=True)
    st.dataframe(frame, use_container_width=True, hide_index=True)
    selected = st.selectbox("Detalle", frame["test_name"].astype(str).tolist())
    row = frame[frame["test_name"].astype(str).eq(selected)].head(1)
    if not row.empty:
        st.subheader("Paso de fallo")
        st.code(row.iloc[0].get("failed_step") or "Sin paso identificado")
        st.subheader("Error")
        st.code(row.iloc[0].get("error_message") or "Sin error identificado")
