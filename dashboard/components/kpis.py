"""KPI components."""

from __future__ import annotations

import pandas as pd
import streamlit as st


def render_pipeline_kpis(frame: pd.DataFrame) -> None:
    total = len(frame)
    success_rate = round(float(frame["status"].eq("success").mean() * 100), 2) if total else 0.0
    avg_duration = round(float(frame["duration"].dropna().mean() or 0), 2) if total else 0.0
    avg_coverage = round(float(frame["coverage"].dropna().mean() or 0), 2) if total and "coverage" in frame else 0.0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Pipelines", total)
    c2.metric("Success rate", f"{success_rate}%")
    c3.metric("Duración promedio", f"{avg_duration}s")
    c4.metric("Coverage promedio", f"{avg_coverage}%")

