"""Extract raw GitLab entities."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from collector.gitlab_client import GitLabClient
from collector.utils import truncate

logger = logging.getLogger(__name__)


@dataclass
class RawDataset:
    projects: list[dict[str, Any]] = field(default_factory=list)
    schedules: list[dict[str, Any]] = field(default_factory=list)
    pipelines: list[dict[str, Any]] = field(default_factory=list)
    jobs: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)


class GitLabExtractor:
    def __init__(self, client: GitLabClient) -> None:
        self.client = client

    def extract(self, updated_after: datetime | None = None) -> RawDataset:
        dataset = RawDataset()
        for project in self.client.iter_projects():
            logger.info("Extracting project id=%s path=%s", project.id, project.path_with_namespace)
            dataset.projects.append(project.attributes)
            dataset.schedules.extend(self._extract_schedules(project))
            pipelines = self._extract_pipelines(project, updated_after)
            dataset.pipelines.extend(pipelines)
            for pipeline in pipelines:
                jobs = self._extract_jobs(project, pipeline["id"])
                dataset.jobs.extend(jobs)
                dataset.artifacts.extend(self._extract_artifacts(jobs))
        return dataset

    def _extract_schedules(self, project: Any) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for schedule in self.client.list_all(project.pipelineschedules):
            attrs = dict(schedule.attributes)
            attrs["project_id"] = project.id
            rows.append(attrs)
        return rows

    def _extract_pipelines(self, project: Any, updated_after: datetime | None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {}
        if updated_after:
            params["updated_after"] = updated_after.isoformat()
        rows: list[dict[str, Any]] = []
        for pipeline_ref in self.client.list_all(project.pipelines, **params):
            pipeline = project.pipelines.get(pipeline_ref.id)
            attrs = dict(pipeline.attributes)
            attrs["project_id"] = project.id
            rows.append(attrs)
        return rows

    def _extract_jobs(self, project: Any, pipeline_id: int) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        pipeline = project.pipelines.get(pipeline_id)
        for job_ref in self.client.list_all(pipeline.jobs, include_retried=True):
            job = project.jobs.get(job_ref.id)
            attrs = dict(job.attributes)
            attrs["project_id"] = project.id
            attrs["pipeline_id"] = pipeline_id
            if attrs.get("status") == "failed":
                try:
                    attrs["trace_summary"] = truncate(job.trace().decode("utf-8", errors="ignore")[-4000:])
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Could not read job trace job_id=%s error=%s", job.id, exc)
            rows.append(attrs)
        return rows

    def _extract_artifacts(self, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for job in jobs:
            for artifact in job.get("artifacts") or []:
                row = dict(artifact)
                row["job_id"] = job["id"]
                row["project_id"] = job["project_id"]
                row["pipeline_id"] = job["pipeline_id"]
                rows.append(row)
        return rows
