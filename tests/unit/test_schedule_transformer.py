from collector.extractor import RawDataset
from collector.transformer import GitLabTransformer


def test_transformer_creates_schedule_execution_from_schedule_name_variable() -> None:
    raw = RawDataset(
        projects=[{"id": 1, "name": "A", "path_with_namespace": "g/a"}],
        schedules=[],
        pipelines=[{"id": 10, "project_id": 1, "status": "success", "source": "schedule", "ref": "main", "sha": "abc"}],
        pipeline_variables=[{"project_id": 1, "pipeline_id": 10, "key": "SCHEDULE_NAME", "value": "Smoke API"}],
        jobs=[
            {"id": 100, "project_id": 1, "pipeline_id": 10, "status": "success", "name": "test", "stage": "test"},
            {"id": 101, "project_id": 1, "pipeline_id": 10, "status": "skipped", "name": "deploy", "stage": "deploy"},
        ],
    )
    data = GitLabTransformer().transform(raw)
    assert data.schedule_executions[0]["pass_count"] == 1
    assert data.schedule_executions[0]["skip_count"] == 1
    assert data.schedules[0]["schedule_name"] == "Smoke API"
