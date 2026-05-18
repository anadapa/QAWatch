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


def schedule_counts_timeline(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Evolución pass/fail/skip")
    data = frame.melt(
        id_vars=["execution_date", "schedule_name"],
        value_vars=["passed_count", "failed_count", "skipped_count"],
        var_name="metric",
        value_name="count",
    )
    return px.line(data, x="execution_date", y="count", color="metric", line_dash="schedule_name", markers=True, title="Evolución pass/fail/skip")


def schedule_status_heatmap(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Estabilidad por schedule")
    data = frame.copy()
    data["day"] = pd.to_datetime(data["execution_date"], utc=True).dt.date
    data["is_failed"] = data["status"].eq("failed").astype(int)
    pivot = data.pivot_table(index="schedule_name", columns="day", values="is_failed", aggfunc="max", fill_value=0)
    return px.imshow(pivot, text_auto=True, aspect="auto", title="Mapa de regresiones")


def schedule_duration_trend(frame: pd.DataFrame) -> go.Figure:
    if frame.empty:
        return empty("Duración histórica")
    return px.line(frame, x="execution_date", y="duration", color="schedule_name", markers=True, title="Duración histórica")
