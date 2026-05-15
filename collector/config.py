"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache


def _csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass(frozen=True)
class Settings:
    postgres_host: str = os.getenv("POSTGRES_HOST", "postgres")
    postgres_port: int = int(os.getenv("POSTGRES_PORT", "5432"))
    postgres_db: str = os.getenv("POSTGRES_DB", "gitlab_analytics")
    postgres_user: str = os.getenv("POSTGRES_USER", "gitlab")
    postgres_password: str = os.getenv("POSTGRES_PASSWORD", "gitlab")
    gitlab_url: str = os.getenv("GITLAB_URL", "https://gitlab.com")
    gitlab_token: str = os.getenv("GITLAB_TOKEN", "")
    gitlab_project_ids: list[str] = None  # type: ignore[assignment]
    gitlab_group_ids: list[str] = None  # type: ignore[assignment]
    collector_interval_seconds: int = int(os.getenv("COLLECTOR_INTERVAL_SECONDS", "300"))
    collector_force_full_sync: bool = os.getenv("COLLECTOR_FORCE_FULL_SYNC", "false").lower() == "true"
    request_timeout_seconds: int = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30"))
    gitlab_per_page: int = int(os.getenv("GITLAB_PER_PAGE", "100"))
    gitlab_initial_lookback_days: int = int(os.getenv("GITLAB_INITIAL_LOOKBACK_DAYS", "2"))
    gitlab_max_pipelines_per_project: int = int(os.getenv("GITLAB_MAX_PIPELINES_PER_PROJECT", "100"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    log_file: str = os.getenv("LOG_FILE", "logs/collector.log")

    def __post_init__(self) -> None:
        object.__setattr__(self, "gitlab_project_ids", _csv(os.getenv("GITLAB_PROJECT_IDS")))
        object.__setattr__(self, "gitlab_group_ids", _csv(os.getenv("GITLAB_GROUP_IDS")))

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
