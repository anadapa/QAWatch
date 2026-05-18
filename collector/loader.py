"""Load transformed data into PostgreSQL using idempotent upserts."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from datetime import datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from collector.transformer import TransformedDataset
from collector.utils import utcnow
from database.models import Artifact, Execution, Failure, Job, Metric, Pipeline, Project, Schedule, ScheduleExecution, Stage, TestResult

logger = logging.getLogger(__name__)
FULL_HISTORY_SCHEDULES = {"health [main]", "smoke [main]"}


@dataclass
class LoadResult:
    execution_id: int | None
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    projects: int = 0
    pipelines: int = 0
    jobs: int = 0
    error_message: str | None = None


class PostgresLoader:
    def __init__(self, session: Session) -> None:
        self.session = session

    def latest_pipeline_update(self) -> datetime | None:
        return self.session.scalar(select(func.max(Pipeline.updated_at_gitlab)))

    def load(self, data: TransformedDataset) -> LoadResult:
        result = LoadResult(execution_id=None, status="running", started_at=utcnow())
        execution = Execution(status="running", started_at=result.started_at)
        self.session.add(execution)
        self.session.flush()
        result.execution_id = execution.id
        try:
            self._upsert(Project, data.projects, ["id"])
            self._upsert(Schedule, data.schedules, ["id"])
            self._upsert(Pipeline, data.pipelines, ["id"])
            self._upsert(Job, data.jobs, ["id"])
            self._upsert(Stage, data.stages, ["project_id", "pipeline_id", "name"])
            self._upsert(Artifact, data.artifacts, ["job_id", "filename", "file_type"])
            self._upsert(Metric, data.metrics, ["project_id", "pipeline_id", "scope_key", "name"])
            self._upsert(Failure, data.failures, ["job_id"])
            self._persist_schedule_executions(data.schedule_executions, data.test_results)
            execution.status = "success"
            execution.finished_at = utcnow()
            execution.projects_count = len(data.projects)
            execution.pipelines_count = len(data.pipelines)
            execution.jobs_count = len(data.jobs)
            self.session.commit()
            result.status = "success"
            result.finished_at = execution.finished_at
            result.projects = len(data.projects)
            result.pipelines = len(data.pipelines)
            result.jobs = len(data.jobs)
            logger.info("Load completed result=%s", asdict(result))
            return result
        except Exception as exc:  # noqa: BLE001
            self.session.rollback()
            execution.status = "failed"
            execution.finished_at = utcnow()
            execution.error_message = str(exc)
            self.session.add(execution)
            self.session.commit()
            logger.exception("Load failed")
            result.status = "failed"
            result.finished_at = execution.finished_at
            result.error_message = str(exc)
            return result

    def _upsert(self, model: type, rows: list[dict], constraint_columns: list[str]) -> None:
        if not rows:
            return
        table_columns = {column.name: column for column in model.__table__.columns}
        for row in rows:
            clean_row = {key: value for key, value in row.items() if key in table_columns}
            stmt = insert(model).values(clean_row)
            update_columns = {
                key: getattr(stmt.excluded, key)
                for key in clean_row
                if key not in constraint_columns and key not in {"id", "created_at_db"}
            }
            if update_columns:
                stmt = stmt.on_conflict_do_update(index_elements=constraint_columns, set_=update_columns)
            else:
                stmt = stmt.on_conflict_do_nothing(index_elements=constraint_columns)
            self.session.execute(stmt)

    def _insert_history(self, model: type, rows: list[dict], constraint_columns: list[str]) -> None:
        if not rows:
            return
        table_columns = {column.name for column in model.__table__.columns}
        for row in rows:
            clean_row = {key: value for key, value in row.items() if key in table_columns}
            stmt = insert(model).values(clean_row)
            if model is ScheduleExecution:
                update_columns = {
                    key: getattr(stmt.excluded, key)
                    for key in clean_row
                    if key not in {"id", "pipeline_id", "created_at_db"}
                }
                stmt = stmt.on_conflict_do_update(
                    index_elements=constraint_columns,
                    set_=update_columns,
                )
            else:
                stmt = stmt.on_conflict_do_nothing(index_elements=constraint_columns)
            self.session.execute(stmt)

    def _persist_schedule_executions(self, executions: list[dict], test_results: list[dict]) -> None:
        if not executions:
            return
        logger.info("Persisting schedule executions count=%s", len(executions))
        self._cleanup_legacy_invalid_schedule_executions()
        tests_by_pipeline: dict[int, list[dict]] = {}
        for test in test_results:
            tests_by_pipeline.setdefault(int(test["pipeline_id"]), []).append(test)

        for execution in executions:
            schedule_name = str(execution.get("schedule_name") or "")
            keep_history = schedule_name.strip().lower() in FULL_HISTORY_SCHEDULES
            if not keep_history:
                existing = self.session.execute(
                    select(ScheduleExecution).where(
                        ScheduleExecution.schedule_name == schedule_name,
                        ScheduleExecution.pipeline_id != execution["pipeline_id"],
                    )
                ).scalars()
                for old_execution in existing:
                    logger.info("Replacing non-historical schedule execution schedule=%s old_pipeline=%s", schedule_name, old_execution.pipeline_id)
                    self.session.execute(delete(TestResult).where(TestResult.execution_id == old_execution.id))
                    self.session.delete(old_execution)
            self._insert_history(ScheduleExecution, [execution], ["pipeline_id"])
            execution_id = self.session.scalar(select(ScheduleExecution.id).where(ScheduleExecution.pipeline_id == execution["pipeline_id"]))
            if execution_id is None:
                continue
            self.session.execute(delete(TestResult).where(TestResult.execution_id == execution_id))
            for test in tests_by_pipeline.get(int(execution["pipeline_id"]), []):
                clean_test = {key: value for key, value in test.items() if key != "pipeline_id"}
                clean_test["execution_id"] = execution_id
                self.session.execute(insert(TestResult).values(clean_test))
            logger.info("Persisted execution schedule=%s pipeline_id=%s tests=%s", schedule_name, execution["pipeline_id"], len(tests_by_pipeline.get(int(execution["pipeline_id"]), [])))

    def _cleanup_legacy_invalid_schedule_executions(self) -> None:
        invalid_ids = self.session.scalars(
            select(ScheduleExecution.id).where(
                or_(
                    ScheduleExecution.schedule_name.is_(None),
                    ScheduleExecution.schedule_name == "",
                    ScheduleExecution.schedule_name.like("Pipeline %"),
                )
            )
        ).all()
        if not invalid_ids:
            return
        logger.info("Cleaning legacy invalid schedule executions count=%s", len(invalid_ids))
        self.session.execute(delete(TestResult).where(TestResult.execution_id.in_(invalid_ids)))
        self.session.execute(delete(ScheduleExecution).where(ScheduleExecution.id.in_(invalid_ids)))
