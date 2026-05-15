"""Reusable Plotly visualizations."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def empty(title: str) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(title=title, template="plotly_white")
    return fig


def status_pie(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Pipelines por estado")
    return px.pie(frame, names="status", title="Pipelines por estado", hole=0.45)


def weekly_trend(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Tendencia semanal")
    data = frame.copy()
    data["week"] = pd.to_datetime(data["created_at"], utc=True).dt.to_period("W").astype(str)
    grouped = data.groupby(["week", "status"]).size().reset_index(name="count")
    return px.line(grouped, x="week", y="count", color="status", markers=True, title="Tendencia semanal")


def duration_by_project(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Duración por proyecto")
    grouped = frame.groupby("path_with_namespace", as_index=False)["duration"].mean()
    return px.bar(grouped, x="path_with_namespace", y="duration", title="Duración promedio por proyecto")


def heatmap_jobs(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Heatmap de jobs")
    pivot = frame.pivot_table(index="stage", columns="status", values="id", aggfunc="count", fill_value=0)
    return px.imshow(pivot, text_auto=True, aspect="auto", title="Jobs por stage y estado")

