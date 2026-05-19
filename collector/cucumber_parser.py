"""Parser for native Cucumber JSON reports (target/cucumber-reports/cucumber.json).

Applies the BDD step-level scenario classification:

* A scenario is **failed** if at least one step has result.status == "failed".
* A scenario is **skipped** if no step is failed and at least one step has status
  in {"skipped", "pending", "undefined"}.
* A scenario is **passed** only when *every* step has status == "passed".

Objects with type == "background" are ignored: a background block is not a test,
it is a hook reused across scenarios in the same feature.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from collector.utils import parse_datetime, truncate

logger = logging.getLogger(__name__)


SCENARIO_TYPE = "scenario"
BACKGROUND_TYPE = "background"

PASSED = "passed"
FAILED = "failed"
SKIPPED = "skipped"
PENDING_STATUSES = {"skipped", "pending", "undefined"}

NANOS_PER_SECOND = 1_000_000_000.0


@dataclass(frozen=True)
class ParsedScenario:
    feature: str
    name: str
    status: str
    duration_seconds: float
    failed_step: str | None = None
    error_message: str | None = None


@dataclass
class ParsedCucumberReport:
    counts: dict[str, int] = field(default_factory=lambda: {"pass": 0, "fail": 0, "skip": 0, "total": 0})
    scenarios: list[ParsedScenario] = field(default_factory=list)
    execution_date: datetime | None = None
    duration: float | None = None
    report_hash: str = ""


def procesar_cucumber_json(content: str | bytes | None) -> ParsedCucumberReport:
    """Parse a Cucumber JSON payload and return aggregated metrics.

    Tolerates: empty input, malformed JSON, missing `elements`, missing `steps`,
    and exotic shapes (some adapters wrap the array in a dict with a `features` key).
    Never raises — returns a zeroed report and logs a warning instead, so the ETL
    keeps running on partial data.
    """
    report = ParsedCucumberReport()
    if not content:
        logger.warning("cucumber.json payload is empty; returning zeroed metrics")
        return report

    text = content.decode("utf-8", errors="ignore") if isinstance(content, bytes) else content
    report.report_hash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("cucumber.json could not be decoded as JSON: %s", exc)
        return report

    features = _coerce_features(payload)
    total_duration_ns = 0

    for feature in features:
        feature_name = str(feature.get("name") or feature.get("uri") or "Unnamed feature")
        for element in feature.get("elements") or []:
            if not isinstance(element, dict):
                continue
            if (element.get("type") or "").lower() != SCENARIO_TYPE:
                continue

            steps = [step for step in (element.get("steps") or []) if isinstance(step, dict)]
            status, failed_step, error_message = _classify_scenario(steps)
            duration_ns = sum(_step_duration_ns(step) for step in steps)
            total_duration_ns += duration_ns

            report.scenarios.append(
                ParsedScenario(
                    feature=truncate(feature_name, 512) or "Unnamed feature",
                    name=truncate(str(element.get("name") or "Unnamed scenario"), 512) or "Unnamed scenario",
                    status=status,
                    duration_seconds=duration_ns / NANOS_PER_SECOND,
                    failed_step=truncate(failed_step, 1000),
                    error_message=truncate(error_message, 4000),
                )
            )

    report.counts = _aggregate_counts(report.scenarios)
    report.duration = total_duration_ns / NANOS_PER_SECOND if total_duration_ns else None
    report.execution_date = _extract_execution_date(features)
    logger.info(
        "Parsed cucumber.json pass=%s fail=%s skip=%s total=%s",
        report.counts["pass"],
        report.counts["fail"],
        report.counts["skip"],
        report.counts["total"],
    )
    return report


def _coerce_features(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("features", "data", "results"):
            inner = payload.get(key)
            if isinstance(inner, list):
                return [item for item in inner if isinstance(item, dict)]
    logger.warning("Unexpected cucumber.json root shape: %s", type(payload).__name__)
    return []


def _classify_scenario(steps: list[dict[str, Any]]) -> tuple[str, str | None, str | None]:
    if not steps:
        # No steps at all is treated as skipped: nothing executed, so it cannot have passed.
        return SKIPPED, None, None

    statuses: list[str] = []
    failed_step_name: str | None = None
    failed_error: str | None = None
    for step in steps:
        result = step.get("result") or {}
        status = str(result.get("status") or "").lower().strip() or "unknown"
        statuses.append(status)
        if status == FAILED and failed_step_name is None:
            failed_step_name = _format_step_name(step)
            failed_error = str(result.get("error_message") or "") or None

    if FAILED in statuses:
        return FAILED, failed_step_name, failed_error
    if any(status in PENDING_STATUSES for status in statuses):
        return SKIPPED, None, None
    if all(status == PASSED for status in statuses):
        return PASSED, None, None
    # Mixed bag with unknown statuses: be conservative and treat as skipped.
    return SKIPPED, None, None


def _format_step_name(step: dict[str, Any]) -> str:
    keyword = str(step.get("keyword") or "").strip()
    name = str(step.get("name") or "").strip()
    return f"{keyword}{name}".strip() or "Unnamed step"


def _step_duration_ns(step: dict[str, Any]) -> int:
    result = step.get("result") or {}
    raw = result.get("duration")
    if not isinstance(raw, (int, float)):
        return 0
    return max(0, int(raw))


def _aggregate_counts(scenarios: list[ParsedScenario]) -> dict[str, int]:
    counts = {"pass": 0, "fail": 0, "skip": 0, "total": 0}
    for scenario in scenarios:
        if scenario.status == PASSED:
            counts["pass"] += 1
        elif scenario.status == FAILED:
            counts["fail"] += 1
        else:
            counts["skip"] += 1
    counts["total"] = counts["pass"] + counts["fail"] + counts["skip"]
    return counts


def _extract_execution_date(features: list[dict[str, Any]]) -> datetime | None:
    for feature in features:
        for element in feature.get("elements") or []:
            if not isinstance(element, dict):
                continue
            for step in element.get("steps") or []:
                if not isinstance(step, dict):
                    continue
                result = step.get("result") or {}
                start = result.get("start_timestamp") or result.get("startTime")
                parsed = parse_datetime(start)
                if parsed:
                    return parsed
    return None
