"""Business rules for GitLab scheduled pipeline executions."""

from __future__ import annotations

from typing import Any


def variables_by_pipeline(rows: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    grouped: dict[int, dict[str, str]] = {}
    for row in rows:
        pipeline_id = int(row["pipeline_id"])
        key = str(row.get("key") or "")
        if not key:
            continue
        grouped.setdefault(pipeline_id, {})[key] = str(row.get("value") or "")
    return grouped


def schedule_variables(row: dict[str, Any]) -> dict[str, str]:
    return {str(item.get("key")): str(item.get("value") or "") for item in row.get("variables") or [] if item.get("key")}


def detect_schedule_name(
    pipeline: dict[str, Any],
    pipeline_vars: dict[str, str],
    schedule: dict[str, Any] | None = None,
) -> str:
    if pipeline_vars.get("SCHEDULE_NAME"):
        return pipeline_vars["SCHEDULE_NAME"].strip()
    if schedule:
        values = schedule_variables(schedule)
        if values.get("SCHEDULE_NAME"):
            return values["SCHEDULE_NAME"].strip()
        if schedule.get("description"):
            return str(schedule["description"]).strip()
    if pipeline.get("description"):
        return str(pipeline["description"]).strip()
    if pipeline.get("name"):
        return str(pipeline["name"]).strip()
    return f"Pipeline {pipeline['id']}"


def calculate_job_counts(jobs: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"pass_count": 0, "fail_count": 0, "skip_count": 0}
    for job in jobs:
        status = str(job.get("status") or "").lower()
        if status == "success":
            counts["pass_count"] += 1
        elif status == "failed":
            counts["fail_count"] += 1
        elif status == "skipped":
            counts["skip_count"] += 1
    return counts
