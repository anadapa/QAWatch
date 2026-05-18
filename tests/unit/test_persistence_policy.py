from collector.loader import FULL_HISTORY_SCHEDULES


def test_full_history_only_for_health_and_smoke() -> None:
    assert "health [main]" in FULL_HISTORY_SCHEDULES
    assert "smoke [main]" in FULL_HISTORY_SCHEDULES
    assert "calificaciones primaria (simple) [main]" not in FULL_HISTORY_SCHEDULES
