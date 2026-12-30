"""Serializable data models shared by the analyzer, fixer and reporters."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

from ._version import __version__

SCHEMA_VERSION = "1.0"
SEVERITY_ORDER = {"low": 1, "medium": 2, "high": 3}
TOOL_INFO = {"name": "AsyncBlock", "command": "asyncblock", "version": __version__}


def _severity(value: str) -> int:
    return SEVERITY_ORDER.get(value, 0)


@dataclass(frozen=True, slots=True)
class Evidence:
    """One call on the path from an async function to a blocking API."""

    role: str
    function: str
    target: str
    rule_id: str
    line: int
    column: int
    end_line: int
    end_column: int
    snippet: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Finding:
    """A single audit finding, anchored at the call site in the async function."""

    rule_id: str
    root_rule_id: str
    category: str
    severity: str
    confidence: str
    message: str
    path: str
    line: int
    column: int
    end_line: int
    end_column: int
    function: str
    target: str
    snippet: str
    is_test: bool
    direct: bool
    fixable: bool
    fingerprint: str
    evidence: tuple[Evidence, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = [item.to_dict() for item in self.evidence]
        return data


@dataclass(frozen=True, slots=True)
class ParseError:
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


def finding_sort_key(finding: Finding) -> tuple[Any, ...]:
    return (
        finding.path,
        finding.line,
        finding.column,
        -_severity(finding.severity),
        finding.rule_id,
        finding.target,
    )


@dataclass(slots=True)
class ScanReport:
    findings: list[Finding] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    files_scanned: int = 0
    files_skipped: int = 0
    parse_errors: list[ParseError] = field(default_factory=list)

    @property
    def by_severity(self) -> dict[str, int]:
        counts = Counter(finding.severity for finding in self.findings)
        return {key: counts.get(key, 0) for key in ("high", "medium", "low")}

    @property
    def by_rule(self) -> dict[str, int]:
        return dict(sorted(Counter(finding.rule_id for finding in self.findings).items()))

    @property
    def by_category(self) -> dict[str, int]:
        return dict(sorted(Counter(finding.category for finding in self.findings).items()))

    def summary(self) -> dict[str, Any]:
        return {
            "files_scanned": self.files_scanned,
            "files_skipped": self.files_skipped,
            "findings": len(self.findings),
            "by_severity": self.by_severity,
            "by_rule": self.by_rule,
            "by_category": self.by_category,
            "by_kind": {
                "direct": sum(finding.direct for finding in self.findings),
                "indirect": sum(not finding.direct for finding in self.findings),
            },
            "fixable": sum(finding.fixable for finding in self.findings),
            "production": sum(not finding.is_test for finding in self.findings),
            "tests": sum(finding.is_test for finding in self.findings),
            "parse_errors": len(self.parse_errors),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "tool": TOOL_INFO,
            "root": ".",
            "summary": self.summary(),
            "files": self.files,
            "parse_errors": [error.to_dict() for error in self.parse_errors],
            "findings": [finding.to_dict() for finding in self.findings],
        }

    def filter(self, predicate: Any) -> ScanReport:
        return ScanReport(
            findings=[finding for finding in self.findings if predicate(finding)],
            files=list(self.files),
            files_scanned=self.files_scanned,
            files_skipped=self.files_skipped,
            parse_errors=list(self.parse_errors),
        )


def finding_at_or_above(finding: Finding, threshold: str) -> bool:
    if threshold == "never":
        return False
    return _severity(finding.severity) >= _severity(threshold)
