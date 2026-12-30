from __future__ import annotations

import json
from typing import Any

from .._version import __version__
from ..models import ScanReport
from ..rules import RULES

_SARIF_SCHEMA = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
)
_LEVEL = {"high": "error", "medium": "warning", "low": "note"}


def to_sarif(report: ScanReport) -> str:
    """Render findings as SARIF 2.1.0 suitable for code-scanning upload."""

    used_rule_ids: list[str] = []
    for finding in report.findings:
        if finding.rule_id not in used_rule_ids:
            used_rule_ids.append(finding.rule_id)
    rule_index = {rule_id: index for index, rule_id in enumerate(used_rule_ids)}
    rules = []
    for rule_id in used_rule_ids:
        rule = RULES[rule_id]
        rules.append(
            {
                "id": rule.id,
                "name": rule.slug,
                "shortDescription": {"text": rule.title},
                "fullDescription": {"text": rule.description},
                "help": {
                    "text": rule.guidance,
                    "markdown": f"**{rule.title}**\n\n{rule.description}\n\n{rule.guidance}",
                },
                "defaultConfiguration": {"level": _LEVEL[rule.severity]},
                "properties": {"tags": ["async", "blocking", rule.category]},
            }
        )

    results: list[dict[str, Any]] = []
    artifact_names: list[str] = []
    for finding in report.findings:
        if finding.path not in artifact_names:
            artifact_names.append(finding.path)
        related = []
        for index, evidence in enumerate(finding.evidence[1:], start=2):
            related.append(
                {
                    "id": index,
                    "message": {
                        "text": f"{evidence.role}: {evidence.target}() in {evidence.function}"
                    },
                    "physicalLocation": {
                        "artifactLocation": {"uri": finding.path},
                        "region": {
                            "startLine": evidence.line,
                            "startColumn": evidence.column + 1,
                            "endLine": evidence.end_line,
                            "endColumn": evidence.end_column + 1,
                        },
                    },
                }
            )
        result: dict[str, Any] = {
            "ruleId": finding.rule_id,
            "ruleIndex": rule_index[finding.rule_id],
            "level": _LEVEL[finding.severity],
            "message": {"text": finding.message},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": finding.path},
                        "region": {
                            "startLine": finding.line,
                            "startColumn": finding.column + 1,
                            "endLine": finding.end_line,
                            "endColumn": finding.end_column + 1,
                            "snippet": {"text": finding.snippet},
                        },
                    }
                }
            ],
            "partialFingerprints": {"asyncblock/v1": finding.fingerprint},
            "properties": {
                "direct": finding.direct,
                "rootRuleId": finding.root_rule_id,
                "confidence": finding.confidence,
                "fixable": finding.fixable,
                "isTest": finding.is_test,
            },
        }
        if related:
            result["relatedLocations"] = related
        results.append(result)

    payload = {
        "$schema": _SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "AsyncBlock",
                        "version": __version__,
                        "semanticVersion": __version__,
                        "rules": rules,
                    }
                },
                "columnKind": "unicodeCodePoints",
                "artifacts": [{"location": {"uri": path}} for path in artifact_names],
                "results": results,
            }
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
