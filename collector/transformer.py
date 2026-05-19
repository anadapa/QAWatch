"""Transform raw GitLab payloads into relational records."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from collector.cucumber_parser import ParsedCucumberReport, ParsedScenario, procesar_cucumber_json
from collector.extractor import RawDataset
from collector.html_report_parser import HtmlReportParser, ParsedHtmlReport, ParsedTestResult
from collector.schedule_metrics import detect_schedule_name, schedule_variables, variables_by_pipeline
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
    schedule_executions: list[dict[str, Any]] = field(default_factory=list)
    test_results: list[dict[str, Any]] = field(default_factory=list)


class GitLabTransformer:
    def transform(self, raw: RawDataset) -> TransformedDataset:
        data = TransformedDataset()
        data.projects = [self._project(row) for row in raw.projects]
        pipeline_vars = variables_by_pipeline(raw.pipeline_variables)
        data.schedules = [self._schedule(row) for row in raw.schedules]
        data.pipelines = [self._pipeline(row) for row in raw.pipelines]
        data.jobs = [self._job(row) for row in raw.jobs]
        data.artifacts = [self._artifact(row) for row in raw.artifacts]
        data.stages = self._stages(data.jobs)
        data.metrics = self._metrics(data.pipelines, data.jobs)
        data.failures = self._failures(data.jobs)
        data.schedule_executions, data.test_results = self._schedule_executions(raw, data, pipeline_vars)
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
        values = schedule_variables(row)
        schedule_name = values.get("SCHEDULE_NAME") or row.get("description") or f"Schedule {row['id']}"
        return {
            "id": row["id"],
            "gitlab_schedule_id": row["id"],
            "schedule_name": schedule_name,
            "project_id": row["project_id"],
            "description": row.get("description"),
            "ref": row.get("ref"),
            "branch": row.get("ref"),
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

    def _schedule_executions(
        self,
        raw: RawDataset,
        data: TransformedDataset,
        pipeline_vars: dict[int, dict[str, str]],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        logger_rows: list[dict[str, Any]] = []
        test_rows: list[dict[str, Any]] = []
        html_parser = HtmlReportParser()
        cucumber_by_pipeline = {int(row["pipeline_id"]): row for row in raw.cucumber_reports}
        html_by_pipeline = {int(row["pipeline_id"]): row for row in raw.html_reports}
        raw_schedules_by_gitlab_id = {int(row["id"]): row for row in raw.schedules}
        schedule_by_pipeline = {int(row["pipeline_id"]): int(row["schedule_id"]) for row in raw.schedule_pipeline_links}
        transformed_schedule_ids = {int(row["id"]) for row in data.schedules}

        for pipeline in data.pipelines:
            variables = pipeline_vars.get(int(pipeline["id"]), {})
            schedule_id = schedule_by_pipeline.get(int(pipeline["id"])) or self._resolve_schedule_id(pipeline, variables, raw.schedules)
            has_schedule_marker = pipeline.get("source") == "schedule" or "SCHEDULE_NAME" in variables or schedule_id is not None
            if not has_schedule_marker:
                continue

            metrics = self._parse_metrics(
                pipeline_id=int(pipeline["id"]),
                cucumber_row=cucumber_by_pipeline.get(int(pipeline["id"])),
                html_row=html_by_pipeline.get(int(pipeline["id"])),
                html_parser=html_parser,
            )
            if metrics is None or metrics["total"] == 0:
                continue

            schedule = raw_schedules_by_gitlab_id.get(schedule_id or 0)
            schedule_name = detect_schedule_name(pipeline, variables, schedule)
            if schedule_id is None:
                schedule_id = -int(pipeline["id"])
            if schedule_id not in transformed_schedule_ids:
                data.schedules.append(
                    {
                        "id": schedule_id,
                        "gitlab_schedule_id": None,
                        "schedule_name": schedule_name,
                        "project_id": pipeline["project_id"],
                        "description": schedule_name,
                        "ref": pipeline.get("ref"),
                        "branch": pipeline.get("ref"),
                        "cron": None,
                        "cron_timezone": None,
                        "active": False,
                        "next_run_at": None,
                        "owner_username": None,
                    }
                )
                transformed_schedule_ids.add(schedule_id)
            status = "failed" if metrics["fail"] > 0 else "success"
            logger_rows.append(
                {
                    "schedule_id": schedule_id,
                    "schedule_name": schedule_name,
                    "pipeline_id": pipeline["id"],
                    "execution_date": metrics["execution_date"] or pipeline.get("started_at") or pipeline.get("created_at"),
                    "status": status,
                    "duration": metrics["duration"] or pipeline.get("duration"),
                    "commit_sha": pipeline.get("sha"),
                    "branch": pipeline.get("ref"),
                    "pass_count": metrics["pass"],
                    "fail_count": metrics["fail"],
                    "skip_count": metrics["skip"],
                    "passed_count": metrics["pass"],
                    "failed_count": metrics["fail"],
                    "skipped_count": metrics["skip"],
                    "total_tests": metrics["total"],
                    "report_hash": metrics["report_hash"],
                }
            )
            for test in metrics["tests"]:
                test_rows.append(
                    {
                        "pipeline_id": pipeline["id"],
                        "test_name": test["test_name"],
                        "status": test["status"],
                        "failed_step": test["failed_step"],
                        "error_message": test["error_message"],
                        "duration": test["duration"],
                    }
                )
        return logger_rows, test_rows

    def _parse_metrics(
        self,
        pipeline_id: int,
        cucumber_row: dict[str, Any] | None,
        html_row: dict[str, Any] | None,
        html_parser: HtmlReportParser,
    ) -> dict[str, Any] | None:
        if cucumber_row:
            parsed = procesar_cucumber_json(cucumber_row.get("content"))
            return self._metrics_from_cucumber(parsed)
        if html_row:
            parsed_html = html_parser.parse(html_row["content"])
            return self._metrics_from_html(parsed_html)
        return None

    def _metrics_from_cucumber(self, parsed: ParsedCucumberReport) -> dict[str, Any]:
        return {
            "pass": parsed.counts["pass"],
            "fail": parsed.counts["fail"],
            "skip": parsed.counts["skip"],
            "total": parsed.counts["total"],
            "execution_date": parsed.execution_date,
            "duration": parsed.duration,
            "report_hash": parsed.report_hash,
            "tests": [self._test_from_cucumber(scenario) for scenario in parsed.scenarios],
        }

    def _metrics_from_html(self, parsed: ParsedHtmlReport) -> dict[str, Any]:
        return {
            "pass": parsed.passed_count,
            "fail": parsed.failed_count,
            "skip": parsed.skipped_count,
            "total": parsed.total_tests,
            "execution_date": parsed.execution_date,
            "duration": parsed.duration,
            "report_hash": parsed.report_hash,
            "tests": [self._test_from_html(test) for test in parsed.test_results],
        }

    def _test_from_cucumber(self, scenario: ParsedScenario) -> dict[str, Any]:
        return {
            "test_name": f"{scenario.feature} :: {scenario.name}" if scenario.feature else scenario.name,
            "status": scenario.status,
            "failed_step": scenario.failed_step,
            "error_message": scenario.error_message,
            "duration": scenario.duration_seconds or None,
        }

    def _test_from_html(self, test: ParsedTestResult) -> dict[str, Any]:
        return {
            "test_name": test.test_name,
            "status": test.status,
            "failed_step": test.failed_step,
            "error_message": test.error_message,
            "duration": test.duration,
        }

    def _resolve_schedule_id(self, pipeline: dict[str, Any], variables: dict[str, str], schedules: list[dict[str, Any]]) -> int | None:
        for key in ("CI_PIPELINE_SCHEDULE_ID", "PIPELINE_SCHEDULE_ID", "SCHEDULE_ID"):
            if variables.get(key) and variables[key].isdigit():
                return int(variables[key])
        if variables.get("SCHEDULE_NAME"):
            expected_name = variables["SCHEDULE_NAME"].strip()
            for schedule in schedules:
                values = schedule_variables(schedule)
                if values.get("SCHEDULE_NAME", "").strip() == expected_name and schedule.get("ref") == pipeline.get("ref"):
                    return int(schedule["id"])
                if str(schedule.get("description") or "").strip() == expected_name and schedule.get("ref") == pipeline.get("ref"):
                    return int(schedule["id"])
        if pipeline.get("source") == "schedule":
            same_ref = [row for row in schedules if row.get("ref") == pipeline.get("ref")]
            if len(same_ref) == 1:
                return int(same_ref[0]["id"])
        return None
