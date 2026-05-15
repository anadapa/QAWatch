from collector.schedule_metrics import calculate_job_counts, detect_schedule_name, variables_by_pipeline


def test_variables_by_pipeline_groups_values() -> None:
    rows = [
        {"pipeline_id": 10, "key": "SCHEDULE_NAME", "value": "Smoke API"},
        {"pipeline_id": 10, "key": "OTHER", "value": "x"},
    ]
    assert variables_by_pipeline(rows)[10]["SCHEDULE_NAME"] == "Smoke API"


def test_detect_schedule_name_prefers_pipeline_variable() -> None:
    pipeline = {"id": 99, "description": "fallback"}
    assert detect_schedule_name(pipeline, {"SCHEDULE_NAME": "Login Regression"}) == "Login Regression"


def test_detect_schedule_name_uses_schedule_description() -> None:
    pipeline = {"id": 99}
    schedule = {"description": "Full Regression", "variables": []}
    assert detect_schedule_name(pipeline, {}, schedule) == "Full Regression"


def test_calculate_job_counts() -> None:
    jobs = [{"status": "success"}, {"status": "success"}, {"status": "failed"}, {"status": "skipped"}]
    assert calculate_job_counts(jobs) == {"pass_count": 2, "fail_count": 1, "skip_count": 1}
