from collector.extractor import RawDataset
from collector.transformer import GitLabTransformer


def test_transformer_creates_schedule_execution_from_schedule_name_variable() -> None:
    raw = RawDataset(
        projects=[{"id": 1, "name": "A", "path_with_namespace": "g/a"}],
        schedules=[],
        pipelines=[{"id": 10, "project_id": 1, "status": "success", "source": "schedule", "ref": "main", "sha": "abc"}],
        pipeline_variables=[{"project_id": 1, "pipeline_id": 10, "key": "SCHEDULE_NAME", "value": "Smoke API"}],
        html_reports=[
            {
                "project_id": 1,
                "pipeline_id": 10,
                "job_id": 100,
                "content": """
                <html><body>
                  <div class="summary"><span>Passed</span><span>1</span></div>
                  <div class="summary"><span>Skipped</span><span>1</span></div>
                  <div class="test"><h3>Scenario A</h3><span>Passed</span></div>
                  <div class="test"><h3>Scenario B</h3><span>Skipped</span></div>
                </body></html>
                """,
            }
        ],
        jobs=[
            {"id": 100, "project_id": 1, "pipeline_id": 10, "status": "success", "name": "test", "stage": "test"},
            {"id": 101, "project_id": 1, "pipeline_id": 10, "status": "skipped", "name": "deploy", "stage": "deploy"},
        ],
    )
    data = GitLabTransformer().transform(raw)
    assert data.schedule_executions[0]["passed_count"] == 1
    assert data.schedule_executions[0]["skipped_count"] == 1
    assert data.schedules[0]["schedule_name"] == "Smoke API"
