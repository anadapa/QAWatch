"""SQLAlchemy engine and session management."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from collector.config import get_settings

settings = get_settings()
engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def create_database(base: object) -> None:
    base.metadata.create_all(bind=engine)  # type: ignore[attr-defined]
    ensure_runtime_schema()


def ensure_runtime_schema() -> None:
    statements = [
        "ALTER TABLE schedules ADD COLUMN IF NOT EXISTS gitlab_schedule_id BIGINT",
        "ALTER TABLE schedules ADD COLUMN IF NOT EXISTS schedule_name VARCHAR(512)",
        "ALTER TABLE schedules ADD COLUMN IF NOT EXISTS branch VARCHAR(255)",
        """
        CREATE TABLE IF NOT EXISTS schedule_executions (
            id BIGSERIAL PRIMARY KEY,
            schedule_id BIGINT NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
            pipeline_id BIGINT NOT NULL UNIQUE REFERENCES pipelines(id) ON DELETE CASCADE,
            execution_date TIMESTAMPTZ,
            status VARCHAR(64) NOT NULL,
            duration DOUBLE PRECISION,
            commit_sha VARCHAR(64),
            branch VARCHAR(255),
            pass_count INTEGER NOT NULL DEFAULT 0,
            fail_count INTEGER NOT NULL DEFAULT 0,
            skip_count INTEGER NOT NULL DEFAULT 0,
            created_at_db TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at_db TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_schedules_gitlab_schedule_id ON schedules(gitlab_schedule_id)",
        "CREATE INDEX IF NOT EXISTS ix_schedules_schedule_name ON schedules(schedule_name)",
        "CREATE INDEX IF NOT EXISTS ix_schedules_branch ON schedules(branch)",
        "CREATE INDEX IF NOT EXISTS ix_schedule_executions_schedule_date ON schedule_executions(schedule_id, execution_date)",
        "CREATE INDEX IF NOT EXISTS ix_schedule_executions_status ON schedule_executions(status)",
        "CREATE INDEX IF NOT EXISTS ix_schedule_executions_branch ON schedule_executions(branch)",
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
