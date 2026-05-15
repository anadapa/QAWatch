"""Read-only dashboard data access."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from sqlalchemy import text

from database.connection import engine


def _where(filters: dict | None = None) -> tuple[str, dict]:
    filters = filters or {}
    clauses: list[str] = []
    params: dict = {}
    if filters.get("projects"):
        clauses.append("p.path_with_namespace = ANY(:projects)")
        params["projects"] = filters["projects"]
    if filters.get("branches"):
        clauses.append("pl.ref = ANY(:branches)")
        params["branches"] = filters["branches"]
    if filters.get("statuses"):
        clauses.append("pl.status = ANY(:statuses)")
        params["statuses"] = filters["statuses"]
    if filters.get("date_from"):
        clauses.append("pl.created_at >= :date_from")
        params["date_from"] = filters["date_from"]
    if filters.get("date_to"):
        clauses.append("pl.created_at <= :date_to")
        params["date_to"] = filters["date_to"]
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def current_filters() -> dict:
    return {
        "projects": st.session_state.get("projects_filter") or [],
        "branches": st.session_state.get("branches_filter") or [],
        "statuses": st.session_state.get("statuses_filter") or [],
        "date_from": st.session_state.get("date_from"),
        "date_to": st.session_state.get("date_to"),
    }


@st.cache_data(ttl=60)
def query_df(sql: str, params: dict | None = None) -> pd.DataFrame:
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def get_filter_options() -> dict[str, list[str]]:
    projects = query_df("SELECT path_with_namespace FROM projects ORDER BY path_with_namespace")
    branches = query_df("SELECT DISTINCT ref FROM pipelines WHERE ref IS NOT NULL ORDER BY ref")
    statuses = query_df("SELECT DISTINCT status FROM pipelines ORDER BY status")
    return {
        "projects": projects["path_with_namespace"].tolist() if not projects.empty else [],
        "branches": branches["ref"].tolist() if not branches.empty else [],
        "statuses": statuses["status"].tolist() if not statuses.empty else [],
    }


def pipelines(filters: dict | None = None) -> pd.DataFrame:
    where, params = _where(filters)
    return query_df(
        f"""
        SELECT pl.*, p.path_with_namespace
        FROM pipelines pl
        JOIN projects p ON p.id = pl.project_id
        {where}
        ORDER BY pl.created_at DESC NULLS LAST
        LIMIT 5000
        """,
        params,
    )


def jobs(filters: dict | None = None) -> pd.DataFrame:
    where, params = _where(filters)
    return query_df(
        f"""
        SELECT j.*, p.path_with_namespace, pl.ref AS pipeline_ref
        FROM jobs j
        JOIN pipelines pl ON pl.id = j.pipeline_id
        JOIN projects p ON p.id = j.project_id
        {where}
        ORDER BY j.created_at DESC NULLS LAST
        LIMIT 10000
        """,
        params,
    )


def failures(filters: dict | None = None) -> pd.DataFrame:
    where, params = _where(filters)
    return query_df(
        f"""
        SELECT f.*, j.name AS job_name, p.path_with_namespace, pl.ref, pl.status
        FROM failures f
        JOIN jobs j ON j.id = f.job_id
        JOIN pipelines pl ON pl.id = f.pipeline_id
        JOIN projects p ON p.id = f.project_id
        {where}
        ORDER BY f.occurred_at DESC NULLS LAST
        LIMIT 5000
        """,
        params,
    )


def dora_metrics(filters: dict | None = None) -> dict[str, float]:
    frame = pipelines(filters)
    if frame.empty:
        return {"deployment_frequency": 0.0, "lead_time_hours": 0.0, "change_failure_rate": 0.0, "mttr_hours": 0.0}
    deployments = frame[frame["status"].eq("success")]
    days = max((pd.Timestamp.utcnow() - pd.to_datetime(frame["created_at"], utc=True).min()).days, 1)
    deployment_frequency = len(deployments) / days
    lead_time_hours = (pd.to_datetime(frame["finished_at"], utc=True) - pd.to_datetime(frame["created_at"], utc=True)).dt.total_seconds().mean() / 3600
    change_failure_rate = (frame["status"].eq("failed").mean() * 100) if len(frame) else 0
    failure_frame = failures(filters)
    mttr_hours = 0.0
    if not failure_frame.empty:
        mttr_hours = frame["duration"].dropna().mean() / 3600 if "duration" in frame else 0.0
    return {
        "deployment_frequency": round(float(deployment_frequency), 2),
        "lead_time_hours": round(float(lead_time_hours or 0), 2),
        "change_failure_rate": round(float(change_failure_rate or 0), 2),
        "mttr_hours": round(float(mttr_hours or 0), 2),
    }

