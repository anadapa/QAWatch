from dashboard.services.data_service import schedule_comparisons


def test_schedule_comparisons_function_is_importable() -> None:
    assert callable(schedule_comparisons)
