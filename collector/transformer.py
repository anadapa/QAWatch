"""Transform raw GitLab payloads into relational records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from collector.extractor import RawDataset
from collector.utils import normalize_status, parse_datetime, safe_float, truncate


@dataclass
class TransformedDataset:
    projects: list[dict[str, Any]] = field(default_factory=list)
    schedules: list[dict[str, Any]] = field(default_factory=list)
    pipelines: list[dict[str, Any]] = field(default_factory=list)
    jobs: list[dict[str, Any]] = field(default_factory=list)
    stages: list[dict[str, Any]] = field(default_factory=list)
    metrics: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)


class GitLabTransformer:
    def transform(self, raw: RawDataset) -> TransformedDataset:
        data = TransformedDataset()
        data.projects = [self._project(row) for row in raw.projects]
        data.schedules = [self._schedule(row) for row in raw.schedules]
        data.pipelines = [self._pipeline(row) for row in raw.pipelines]
        data.jobs = [self._job(row) for row in raw.jobs]
        data.artifacts = [self._artifact(row) for row in raw.artifacts]
        data.stages = self._stages(data.jobs)
        data.metrics = self._metrics(data.pipelines, data.jobs)
        data.failures = self._failures(data.jobs)
        return data

    def _project(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row.get("name"),
            "path_with_namespace": row.get("path_with_namespace"),
            "web_url": row.get("web_url"),
            "default_branch": row.get("default_branch"),
            "visibility": row.get("visibility"),
        }

    def _schedule(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "description": row.get("description"),
            "ref": row.get("ref"),
            "cron": row.get("cron"),
            "cron_timezone": row.get("cron_timezone"),
            "active": bool(row.get("active")),
            "next_run_at": parse_datetime(row.get("next_run_at")),
            "owner_username": (row.get("owner") or {}).get("username"),
        }

    def _pipeline(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "iid": row.get("iid"),
            "sha": row.get("sha"),
            "ref": row.get("ref"),
            "source": row.get("source"),
            "status": normalize_status(row.get("status")),
            "created_at": parse_datetime(row.get("created_at")),
            "updated_at_gitlab": parse_datetime(row.get("updated_at")),
            "started_at": parse_datetime(row.get("started_at")),
            "finished_at": parse_datetime(row.get("finished_at")),
            "duration": safe_float(row.get("duration")),
            "coverage": safe_float(row.get("coverage")),
            "web_url": row.get("web_url"),
            "user_username": (row.get("user") or {}).get("username"),
        }

    def _job(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": row["id"],
            "project_id": row["project_id"],
            "pipeline_id": row["pipeline_id"],
            "name": row.get("name"),
            "stage": row.get("stage") or "unknown",
            "status": normalize_status(row.get("status")),
            "ref": row.get("ref"),
            "branch": row.get("ref"),
            "allow_failure": bool(row.get("allow_failure")),
            "created_at": parse_datetime(row.get("created_at")),
            "started_at": parse_datetime(row.get("started_at")),
            "finished_at": parse_datetime(row.get("finished_at")),
            "duration": safe_float(row.get("duration")),
            "queued_duration": safe_float(row.get("queued_duration")),
            "coverage": safe_float(row.get("coverage")),
            "web_url": row.get("web_url"),
            "runner_description": (row.get("runner") or {}).get("description"),
            "user_username": (row.get("user") or {}).get("username"),
            "trace_summary": row.get("trace_summary"),
            "failure_reason": row.get("failure_reason"),
        }

    def _artifact(self, row: dict[str, Any]) -> dict[str, Any]:
        return {
            "job_id": row["job_id"],
            "project_id": row["project_id"],
            "pipeline_id": row["pipeline_id"],
            "file_type": row.get("file_type"),
            "filename": row.get("filename"),
            "size": row.get("size"),
        }

    def _stages(self, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not jobs:
            return []
        frame = pd.DataFrame(jobs)
        grouped = frame.groupby(["project_id", "pipeline_id", "stage"], dropna=False)
        rows: list[dict[str, Any]] = []
        for (project_id, pipeline_id, stage), group in grouped:
            rows.append(
                {
                    "project_id": int(project_id),
                    "pipeline_id": int(pipeline_id),
                    "name": str(stage),
                    "status": "failed" if "failed" in set(group["status"]) else "success",
                    "duration": safe_float(group["duration"].sum()),
                    "job_count": int(len(group)),
                }
            )
        return rows

    def _metrics(self, pipelines: list[dict[str, Any]], jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for pipeline in pipelines:
            for key in ("duration", "coverage"):
                if pipeline.get(key) is not None:
                    rows.append(
                        {
                            "project_id": pipeline["project_id"],
                            "pipeline_id": pipeline["id"],
                            "scope_key": "pipeline",
                            "name": key,
                            "value": pipeline[key],
                        }
                    )
        for job in jobs:
            if job.get("duration") is not None:
                rows.append(
                    {
                        "project_id": job["project_id"],
                        "pipeline_id": job["pipeline_id"],
                        "job_id": job["id"],
                        "scope_key": f"job:{job['id']}",
                        "name": "job_duration",
                        "value": job["duration"],
                    }
                )
        return rows

    def _failures(self, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [
            {
                "project_id": job["project_id"],
                "pipeline_id": job["pipeline_id"],
                "job_id": job["id"],
                "failure_reason": truncate(job.get("failure_reason") or "failed"),
                "log_summary": truncate(job.get("trace_summary")),
                "occurred_at": job.get("finished_at") or job.get("created_at"),
            }
            for job in jobs
            if job.get("status") == "failed"
        ]
