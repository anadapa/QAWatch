from collector.extractor import RawDataset
from collector.transformer import GitLabTransformer


def test_transformer_creates_failure_for_failed_job() -> None:
    raw = RawDataset(
        projects=[{"id": 1, "name": "A", "path_with_namespace": "g/a"}],
        pipelines=[{"id": 10, "project_id": 1, "status": "failed"}],
        jobs=[{"id": 100, "project_id": 1, "pipeline_id": 10, "status": "failed", "name": "test", "stage": "test"}],
    )
    data = GitLabTransformer().transform(raw)
    assert data.failures[0]["job_id"] == 100
    assert data.jobs[0]["status"] == "failed"

