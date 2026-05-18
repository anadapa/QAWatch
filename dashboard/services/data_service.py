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


def schedule_filters() -> dict:
    return {
        "projects": st.session_state.get("projects_filter") or [],
        "branches": st.session_state.get("branches_filter") or [],
        "statuses": st.session_state.get("statuses_filter") or [],
        "date_from": st.session_state.get("date_from"),
        "date_to": st.session_state.get("date_to"),
        "schedule_names": st.session_state.get("schedule_names_filter") or [],
    }


def _schedule_where(filters: dict | None = None) -> tuple[str, dict]:
    filters = filters or {}
    clauses: list[str] = []
    params: dict = {}
    if filters.get("projects"):
        clauses.append("p.path_with_namespace = ANY(:projects)")
        params["projects"] = filters["projects"]
    if filters.get("branches"):
        clauses.append("se.branch = ANY(:branches)")
        params["branches"] = filters["branches"]
    if filters.get("statuses"):
        clauses.append("se.status = ANY(:statuses)")
        params["statuses"] = filters["statuses"]
    if filters.get("schedule_names"):
        clauses.append("s.schedule_name = ANY(:schedule_names)")
        params["schedule_names"] = filters["schedule_names"]
    if filters.get("date_from"):
        clauses.append("se.execution_date >= :date_from")
        params["date_from"] = filters["date_from"]
    if filters.get("date_to"):
        clauses.append("se.execution_date <= :date_to")
        params["date_to"] = filters["date_to"]
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def schedule_name_options() -> list[str]:
    frame = query_df("SELECT DISTINCT schedule_name FROM schedules WHERE schedule_name IS NOT NULL ORDER BY schedule_name")
    return frame["schedule_name"].tolist() if not frame.empty else []


def schedule_history(filters: dict | None = None) -> pd.DataFrame:
    where, params = _schedule_where(filters)
    return query_df(
        f"""
        SELECT
            se.id,
            s.schedule_name,
            p.path_with_namespace,
            se.pipeline_id,
            se.execution_date,
            se.status,
            se.duration,
            se.commit_sha,
            se.branch,
            se.passed_count,
            se.failed_count,
            se.skipped_count,
            se.total_tests,
            CASE
                WHEN se.total_tests = 0 THEN 0
                ELSE ROUND((se.passed_count::numeric / se.total_tests) * 100, 2)
            END AS success_rate
        FROM schedule_executions se
        JOIN schedules s ON s.id = se.schedule_id
        JOIN projects p ON p.id = s.project_id
        {where}
        ORDER BY se.execution_date DESC NULLS LAST
        LIMIT 10000
        """,
        params,
    )


def latest_schedule_summary(filters: dict | None = None) -> pd.DataFrame:
    where, params = _schedule_where(filters)
    return query_df(
        f"""
        WITH ranked AS (
            SELECT
                COALESCE(se.schedule_name, s.schedule_name) AS schedule_label,
                p.path_with_namespace,
                se.*,
                ROW_NUMBER() OVER (PARTITION BY se.schedule_id ORDER BY se.execution_date DESC NULLS LAST, se.id DESC) AS rn
            FROM schedule_executions se
            JOIN schedules s ON s.id = se.schedule_id
            JOIN projects p ON p.id = s.project_id
            {where}
        )
        SELECT
            schedule_label AS schedule_name,
            path_with_namespace,
            status AS ultimo_status,
            passed_count,
            failed_count,
            skipped_count,
            total_tests,
            execution_date AS ultima_ejecucion,
            duration,
            branch,
            pipeline_id,
            commit_sha
        FROM ranked
        WHERE rn = 1
        ORDER BY ultima_ejecucion DESC NULLS LAST
        """,
        params,
    )


def schedule_comparisons(filters: dict | None = None) -> pd.DataFrame:
    where, params = _schedule_where(filters)
    return query_df(
        f"""
        WITH ranked AS (
            SELECT
                COALESCE(se.schedule_name, s.schedule_name) AS schedule_label,
                p.path_with_namespace,
                se.*,
                ROW_NUMBER() OVER (PARTITION BY se.schedule_id ORDER BY se.execution_date DESC NULLS LAST, se.id DESC) AS rn
            FROM schedule_executions se
            JOIN schedules s ON s.id = se.schedule_id
            JOIN projects p ON p.id = s.project_id
            {where}
        ),
        pivoted AS (
            SELECT
                schedule_label AS schedule_name,
                path_with_namespace,
                MAX(CASE WHEN rn = 1 THEN status END) AS current_status,
                MAX(CASE WHEN rn = 2 THEN status END) AS previous_status,
                MAX(CASE WHEN rn = 1 THEN failed_count END) AS current_fail,
                MAX(CASE WHEN rn = 2 THEN failed_count END) AS previous_fail,
                MAX(CASE WHEN rn = 1 THEN passed_count END) AS current_pass,
                MAX(CASE WHEN rn = 2 THEN passed_count END) AS previous_pass,
                MAX(CASE WHEN rn = 1 THEN skipped_count END) AS current_skip,
                MAX(CASE WHEN rn = 2 THEN skipped_count END) AS previous_skip,
                MAX(CASE WHEN rn = 1 THEN duration END) AS current_duration,
                MAX(CASE WHEN rn = 2 THEN duration END) AS previous_duration,
                MAX(CASE WHEN rn = 1 THEN execution_date END) AS current_execution_date,
                COUNT(*) AS total_executions
            FROM ranked
            WHERE rn <= 2
            GROUP BY schedule_label, path_with_namespace
        )
        SELECT
            *,
            COALESCE(current_fail, 0) - COALESCE(previous_fail, 0) AS fail_delta,
            COALESCE(current_pass, 0) - COALESCE(previous_pass, 0) AS pass_delta,
            CASE
                WHEN previous_fail IS NULL OR previous_fail = 0 THEN NULL
                ELSE ROUND(((current_fail - previous_fail)::numeric / previous_fail) * 100, 2)
            END AS fail_delta_pct
        FROM pivoted
        ORDER BY current_execution_date DESC NULLS LAST
        """,
        params,
    )


def health_smoke_history(filters: dict | None = None) -> pd.DataFrame:
    filters = dict(filters or {})
    selected = filters.get("schedule_names") or []
    health_names = ["Health [Main]", "Smoke [Main]"]
    filters["schedule_names"] = [name for name in selected if name in health_names] or health_names
    return schedule_history(filters)


def test_failures(filters: dict | None = None) -> pd.DataFrame:
    where, params = _schedule_where(filters)
    return query_df(
        f"""
        SELECT
            tr.id,
            s.schedule_name,
            p.path_with_namespace,
            se.pipeline_id,
            se.execution_date,
            se.branch,
            tr.test_name,
            tr.status,
            tr.failed_step,
            tr.error_message,
            tr.duration
        FROM test_results tr
        JOIN schedule_executions se ON se.id = tr.execution_id
        JOIN schedules s ON s.id = se.schedule_id
        JOIN projects p ON p.id = s.project_id
        {where}
        {" AND " if where else " WHERE "} tr.status = 'failed'
        ORDER BY se.execution_date DESC NULLS LAST
        LIMIT 10000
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
