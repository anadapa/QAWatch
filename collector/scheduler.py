"""Collector entrypoint and scheduler loop."""

from __future__ import annotations

import logging
import os
import time

from collector.config import get_settings
from collector.extractor import GitLabExtractor
from collector.gitlab_client import GitLabClient
from collector.loader import PostgresLoader
from collector.logger import configure_logging
from collector.transformer import GitLabTransformer
from collector.utils import utcnow
from database.connection import create_database, session_scope
from database.models import Base, Execution

logger = logging.getLogger(__name__)


def run_once() -> None:
    settings = get_settings()
    create_database(Base)
    if not settings.gitlab_token or not (settings.gitlab_project_ids or settings.gitlab_group_ids):
        logger.warning("GitLab collector skipped because GITLAB_TOKEN and project/group ids are required")
        with session_scope() as session:
            execution = Execution(
                status="skipped",
                started_at=utcnow(),
                finished_at=utcnow(),
                error_message="Missing GITLAB_TOKEN or GITLAB_PROJECT_IDS/GITLAB_GROUP_IDS",
            )
            session.add(execution)
            session.commit()
        return
    client = GitLabClient(settings)
    extractor = GitLabExtractor(client)
    transformer = GitLabTransformer()
    with session_scope() as session:
        loader = PostgresLoader(session)
        raw = extractor.extract(updated_after=loader.latest_pipeline_update())
        transformed = transformer.transform(raw)
        loader.load(transformed)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_file)
    run_mode = os.getenv("COLLECTOR_RUN_MODE", "loop").lower()
    logger.info("Collector started mode=%s", run_mode)
    if run_mode == "once":
        run_once()
        return
    while True:
        try:
            run_once()
        except Exception:  # noqa: BLE001
            logger.exception("Collector iteration failed")
        time.sleep(settings.collector_interval_seconds)


if __name__ == "__main__":
    main()
