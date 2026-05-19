"""Tests for collector.cucumber_parser.procesar_cucumber_json."""

from __future__ import annotations

import json

from collector.cucumber_parser import procesar_cucumber_json


def _scenario(name: str, steps: list[dict]) -> dict:
    return {"type": "scenario", "name": name, "steps": steps}


def _step(status: str, name: str = "step", duration_ns: int = 1_000_000_000) -> dict:
    return {
        "keyword": "Given ",
        "name": name,
        "result": {"status": status, "duration": duration_ns},
    }


def test_passed_scenario_requires_all_steps_passed() -> None:
    payload = [
        {
            "name": "F",
            "elements": [
                _scenario("ok", [_step("passed"), _step("passed")]),
            ],
        }
    ]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 1, "fail": 0, "skip": 0, "total": 1}


def test_failed_scenario_when_any_step_fails() -> None:
    payload = [
        {
            "name": "F",
            "elements": [
                _scenario(
                    "boom",
                    [_step("passed"), _step("failed", "boom step"), _step("skipped")],
                ),
            ],
        }
    ]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 0, "fail": 1, "skip": 0, "total": 1}
    assert report.scenarios[0].failed_step == "Given boom step"


def test_skipped_scenario_when_no_fail_and_some_pending() -> None:
    payload = [
        {
            "name": "F",
            "elements": [
                _scenario("partial", [_step("passed"), _step("pending")]),
                _scenario("undef", [_step("undefined")]),
                _scenario("skip", [_step("skipped")]),
            ],
        }
    ]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 0, "fail": 0, "skip": 3, "total": 3}


def test_background_blocks_are_ignored() -> None:
    payload = [
        {
            "name": "F",
            "elements": [
                {"type": "background", "name": "bg", "steps": [_step("failed")]},
                _scenario("real", [_step("passed")]),
            ],
        }
    ]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 1, "fail": 0, "skip": 0, "total": 1}


def test_multiple_features_aggregated() -> None:
    payload = [
        {"name": "F1", "elements": [_scenario("a", [_step("passed")])]},
        {"name": "F2", "elements": [_scenario("b", [_step("failed")])]},
        {"name": "F3", "elements": [_scenario("c", [_step("skipped")])]},
    ]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 1, "fail": 1, "skip": 1, "total": 3}


def test_empty_payload_returns_zeros() -> None:
    report = procesar_cucumber_json("")
    assert report.counts == {"pass": 0, "fail": 0, "skip": 0, "total": 0}
    assert report.scenarios == []


def test_malformed_json_does_not_raise() -> None:
    report = procesar_cucumber_json("{not valid json")
    assert report.counts == {"pass": 0, "fail": 0, "skip": 0, "total": 0}


def test_scenario_without_steps_counts_as_skipped() -> None:
    payload = [{"name": "F", "elements": [_scenario("empty", [])]}]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 0, "fail": 0, "skip": 1, "total": 1}


def test_dict_wrapper_with_features_key() -> None:
    payload = {"features": [{"name": "F", "elements": [_scenario("a", [_step("passed")])]}]}
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.counts == {"pass": 1, "fail": 0, "skip": 0, "total": 1}


def test_duration_aggregates_step_nanoseconds() -> None:
    payload = [
        {
            "name": "F",
            "elements": [
                _scenario("a", [_step("passed", duration_ns=500_000_000), _step("passed", duration_ns=500_000_000)]),
            ],
        }
    ]
    report = procesar_cucumber_json(json.dumps(payload))
    assert report.duration == 1.0