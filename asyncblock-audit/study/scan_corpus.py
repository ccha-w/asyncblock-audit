"""Run AsyncBlock on the pinned corpus and write reproducible result artefacts."""

from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

from asyncblock.analyzer import ScanOptions, scan_paths

STUDY = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDY))
from baseline_scope_agnostic import scope_agnostic_direct_calls  # noqa: E402

FINDING_COLUMNS = [
    "project",
    "repo",
    "tag",
    "commit",
    "rule_id",
    "root_rule_id",
    "severity",
    "confidence",
    "category",
    "path",
    "line",
    "column",
    "function",
    "target",
    "direct",
    "fixable",
    "fingerprint",
    "message",
    "snippet",
    "evidence",
]


def export_production_findings(findings: list[dict[str, object]], destination: Path) -> None:
    with destination.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FINDING_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for finding in findings:
            evidence = finding.get("evidence", [])
            row = dict(finding)
            row["evidence"] = " -> ".join(f"{item['target']}@{item['line']}" for item in evidence)
            writer.writerow(row)


def main() -> int:
    manifest = json.loads((STUDY / "corpus.json").read_text(encoding="utf-8"))
    results = STUDY / "results"
    raw_dir = results / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    summary_rows: list[dict[str, object]] = []
    production_findings: list[dict[str, object]] = []

    for project in manifest["projects"]:
        name = project["name"]
        root = STUDY / "corpus" / name
        if not root.is_dir():
            raise SystemExit(f"Missing corpus directory {root}; run fetch_corpus.py first")
        started = time.perf_counter()
        report = scan_paths([root], ScanOptions(include_tests=True))
        elapsed = time.perf_counter() - started
        payload = report.to_dict()
        payload["project"] = project
        payload["scan_seconds"] = round(elapsed, 3)
        (raw_dir / f"{name}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        production = [finding for finding in report.findings if not finding.is_test]
        tests = [finding for finding in report.findings if finding.is_test]
        prod_severity = Counter(finding.severity for finding in production)
        baseline = scope_agnostic_direct_calls(root)
        row: dict[str, object] = {
            "project": name,
            "repo": project["repo"],
            "group": project["group"],
            "tag": project["tag"],
            "commit": project["commit"],
            "files_scanned": report.files_scanned,
            "files_skipped": report.files_skipped,
            "parse_errors": len(report.parse_errors),
            "prod_findings": len(production),
            "test_findings": len(tests),
            "high": prod_severity.get("high", 0),
            "medium": prod_severity.get("medium", 0),
            "low": prod_severity.get("low", 0),
            "direct": sum(finding.direct for finding in production),
            "indirect": sum(not finding.direct for finding in production),
            "fixable": sum(finding.fixable for finding in production),
            "baseline_direct_calls": baseline["direct_calls"],
            "baseline_files": baseline["files_scanned"],
            "baseline_parse_errors": baseline["parse_errors"],
            "scan_seconds": round(elapsed, 3),
        }
        summary_rows.append(row)
        for finding in production:
            production_findings.append(
                {
                    "project": name,
                    "repo": project["repo"],
                    "tag": project["tag"],
                    "commit": project["commit"],
                    **finding.to_dict(),
                }
            )
        print(
            f"{name:15} files={report.files_scanned:4} prod={len(production):3} "
            f"tests={len(tests):3} high/med/low={row['high']}/{row['medium']}/{row['low']} "
            f"direct/indirect={row['direct']}/{row['indirect']} "
            f"baseline={baseline['direct_calls']:4} parse_errors={len(report.parse_errors)} "
            f"time={elapsed:.2f}s",
            flush=True,
        )

    summary_fields = list(summary_rows[0])
    with (results / "summary.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=summary_fields)
        writer.writeheader()
        writer.writerows(summary_rows)

    if production_findings:
        export_production_findings(production_findings, results / "production_findings.csv")

    aggregate = {
        "snapshot_date": manifest["snapshot_date"],
        "projects": len(summary_rows),
        "files_scanned": sum(int(row["files_scanned"]) for row in summary_rows),
        "prod_findings": sum(int(row["prod_findings"]) for row in summary_rows),
        "test_findings": sum(int(row["test_findings"]) for row in summary_rows),
        "high": sum(int(row["high"]) for row in summary_rows),
        "medium": sum(int(row["medium"]) for row in summary_rows),
        "low": sum(int(row["low"]) for row in summary_rows),
        "direct": sum(int(row["direct"]) for row in summary_rows),
        "indirect": sum(int(row["indirect"]) for row in summary_rows),
        "fixable": sum(int(row["fixable"]) for row in summary_rows),
        "baseline_direct_calls": sum(int(row["baseline_direct_calls"]) for row in summary_rows),
        "parse_errors": sum(int(row["parse_errors"]) for row in summary_rows),
        "by_project": {str(row["project"]): row["prod_findings"] for row in summary_rows},
        "by_rule": dict(sorted(Counter(item["rule_id"] for item in production_findings).items())),
        "by_category": dict(
            sorted(Counter(item["category"] for item in production_findings).items())
        ),
    }
    (results / "summary.json").write_text(
        json.dumps(aggregate, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("\nAggregate:", json.dumps(aggregate, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
