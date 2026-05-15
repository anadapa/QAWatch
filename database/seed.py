"""Optional seed script for local smoke testing."""

from __future__ import annotations

from database.connection import create_database, session_scope
from database.models import Base, Project


def main() -> None:
    create_database(Base)
    with session_scope() as session:
        session.merge(Project(id=1, name="Demo", path_with_namespace="demo/project", web_url="https://gitlab.com/demo/project"))
        session.commit()


if __name__ == "__main__":
    main()

