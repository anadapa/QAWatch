"""Parser for target/HtmlReport/index.html reports."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

from collector.utils import parse_datetime, safe_float, truncate

logger = logging.getLogger(__name__)


STATUS_ALIASES = {
    "passed": "passed",
    "pass": "passed",
    "success": "passed",
    "failed": "failed",
    "fail": "failed",
    "error": "failed",
    "skipped": "skipped",
    "skip": "skipped",
    "ignored": "skipped",
}


@dataclass
class ParsedTestResult:
    test_name: str
    status: str
    failed_step: str | None = None
    error_message: str | None = None
    duration: float | None = None


@dataclass
class ParsedHtmlReport:
    passed_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    total_tests: int = 0
    execution_date: datetime | None = None
    duration: float | None = None
    report_hash: str = ""
    test_results: list[ParsedTestResult] = field(default_factory=list)


class HtmlReportParser:
    """Parses Extent-style HTML reports using BeautifulSoup as the primary parser."""

    def parse(self, html: str | bytes) -> ParsedHtmlReport:
        logger.info("Parsing html report")
        text = html.decode("utf-8", errors="ignore") if isinstance(html, bytes) else html
        report_hash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
        soup = BeautifulSoup(text, "lxml")
        report = ParsedHtmlReport(report_hash=report_hash)
        report.test_results = self._extract_tests(soup)
        counts = {"passed": 0, "failed": 0, "skipped": 0}
        if report.test_results:
            counts = {
                "passed": sum(1 for item in report.test_results if item.status == "passed"),
                "failed": sum(1 for item in report.test_results if item.status == "failed"),
                "skipped": sum(1 for item in report.test_results if item.status == "skipped"),
            }
        if not any(counts.values()):
            counts = self._extract_summary_counts(soup)
        report.passed_count = counts["passed"]
        report.failed_count = counts["failed"]
        report.skipped_count = counts["skipped"]
        report.total_tests = report.passed_count + report.failed_count + report.skipped_count
        report.execution_date = self._extract_execution_date(soup)
        report.duration = self._extract_duration(soup)
        logger.info(
            "Extracted html metrics passed=%s failed=%s skipped=%s tests=%s",
            report.passed_count,
            report.failed_count,
            report.skipped_count,
            len(report.test_results),
        )
        return report

    def _extract_summary_counts(self, soup: BeautifulSoup) -> dict[str, int]:
        counts = {"passed": 0, "failed": 0, "skipped": 0}
        candidates = soup.select(".card, .card-panel, .status, .summary, .test-status, li, tr, td, span, div")
        for element in candidates:
            compact = self._clean(element.get_text(" ", strip=True)).lower()
            for raw_status, status in STATUS_ALIASES.items():
                if raw_status not in compact:
                    continue
                value = self._nearest_number(element)
                if value is not None:
                    counts[status] = max(counts[status], value)
        script_text = " ".join(script.get_text(" ", strip=True) for script in soup.find_all("script"))
        for status in counts:
            for pattern in (rf"{status}\D{{0,30}}(\d+)", rf"(\d+)\D{{0,30}}{status}"):
                matches = [int(match) for match in re.findall(pattern, script_text, flags=re.IGNORECASE)]
                if matches:
                    counts[status] = max(counts[status], max(matches))
        return counts

    def _extract_tests(self, soup: BeautifulSoup) -> list[ParsedTestResult]:
        rows: list[ParsedTestResult] = []
        for table_row in soup.select("tr"):
            cells = [self._clean(cell.get_text(" ", strip=True)) for cell in table_row.find_all(["td", "th"])]
            status = self._find_status(" ".join(cells))
            if status and len(cells) >= 2:
                name = next((cell for cell in cells if not self._find_status(cell) and not cell.isdigit()), cells[0])
                rows.append(ParsedTestResult(test_name=truncate(name, 512) or "Unnamed test", status=status))
        for node in soup.select(".test, .test-item, .test-content, .scenario, .node, .card"):
            node_text = self._clean(node.get_text(" ", strip=True))
            status = self._find_status(node_text) or self._status_from_attrs(node)
            if not status:
                continue
            title = self._node_title(node) or node_text[:160] or "Unnamed test"
            failed_step, error = self._failure_details(node, status)
            item = ParsedTestResult(
                test_name=truncate(title, 512) or "Unnamed test",
                status=status,
                failed_step=truncate(failed_step, 1000),
                error_message=truncate(error, 4000),
                duration=self._extract_duration(node),
            )
            if not any(existing.test_name == item.test_name and existing.status == item.status for existing in rows):
                rows.append(item)
        return rows

    def _failure_details(self, node: Any, status: str) -> tuple[str | None, str | None]:
        if status != "failed":
            return None, None
        failed_nodes = node.select(".fail, .failed, .error, .exception, .stacktrace, .log")
        if not failed_nodes:
            failed_nodes = [node]
        details = [self._clean(item.get_text(" ", strip=True)) for item in failed_nodes]
        details = [item for item in details if item]
        failed_step = next((item for item in details if len(item) < 1000), None)
        error = max(details, key=len) if details else None
        return failed_step, error

    def _extract_execution_date(self, soup: BeautifulSoup) -> datetime | None:
        for label in ("start time", "started", "fecha", "execution date"):
            node = soup.find(string=re.compile(label, re.IGNORECASE))
            if node:
                parsed = parse_datetime(node.parent.get_text(" ", strip=True) if node.parent else str(node))
                if parsed:
                    return parsed
        return None

    def _extract_duration(self, soup_or_node: Any) -> float | None:
        text = self._clean(soup_or_node.get_text(" ", strip=True)) if hasattr(soup_or_node, "get_text") else str(soup_or_node)
        match = re.search(r"(\d+(?:\.\d+)?)\s*(ms|millisecond|milliseconds|s|sec|seconds|min|minutes|h|hours)", text, flags=re.IGNORECASE)
        if not match:
            return None
        value = safe_float(match.group(1)) or 0.0
        unit = match.group(2).lower()
        if unit.startswith("ms") or unit.startswith("milli"):
            return value / 1000
        if unit.startswith("min"):
            return value * 60
        if unit.startswith("h"):
            return value * 3600
        return value

    def _nearest_number(self, element: Any) -> int | None:
        text = self._clean(element.get_text(" ", strip=True))
        numbers = [int(item) for item in re.findall(r"\b\d+\b", text)]
        if numbers:
            return max(numbers)
        siblings = list(element.find_all_next(string=re.compile(r"\d+"), limit=2))
        for sibling in siblings:
            found = re.search(r"\d+", str(sibling))
            if found:
                return int(found.group(0))
        return None

    def _find_status(self, text: str) -> str | None:
        lowered = text.lower()
        for alias, status in STATUS_ALIASES.items():
            if re.search(rf"\b{re.escape(alias)}\b", lowered):
                return status
        return None

    def _status_from_attrs(self, node: Any) -> str | None:
        values: list[str] = []
        for attr in ("class", "status", "data-status"):
            raw = node.get(attr)
            if isinstance(raw, list):
                values.extend(str(item) for item in raw)
            elif raw:
                values.append(str(raw))
        return self._find_status(" ".join(values))

    def _node_title(self, node: Any) -> str | None:
        for selector in ("h1", "h2", "h3", "h4", ".name", ".test-name", ".scenario-name", ".card-title"):
            child = node.select_one(selector)
            if child:
                title = self._clean(child.get_text(" ", strip=True))
                if title:
                    return title
        if node.get("name"):
            return str(node.get("name"))
        if node.get("data-name"):
            return str(node.get("data-name"))
        return None

    def _clean(self, value: str) -> str:
        return " ".join(value.split())
