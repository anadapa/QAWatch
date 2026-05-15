from database.models import Project


def test_project_model_tablename() -> None:
    assert Project.__tablename__ == "projects"

