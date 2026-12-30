from __future__ import annotations

from ..models import ScanReport


def format_console(report: ScanReport, *, max_findings: int = 40) -> str:
    summary = report.summary()
    severity = summary["by_severity"]
    lines = [
        f"AsyncBlock — {summary['findings']} finding(s) in {summary['files_scanned']} file(s)",
        (
            f"  high {severity['high']}  medium {severity['medium']}  low {severity['low']}"
            f"  | fixable {summary['fixable']}  | skipped {report.files_skipped}"
            f"  | parse errors {summary['parse_errors']}"
        ),
    ]
    if report.parse_errors:
        lines.append("Parse errors:")
        for error in report.parse_errors[:5]:
            message = error.message.splitlines()[0] if error.message else "invalid syntax"
            lines.append(f"  ! {error.path}: {message[:180]}")
        if len(report.parse_errors) > 5:
            lines.append(f"  ... {len(report.parse_errors) - 5} more")
    if report.findings:
        lines.append("")
    for finding in report.findings[:max_findings]:
        kind = "direct" if finding.direct else f"helper -> {finding.root_rule_id}"
        fix = "fixable" if finding.fixable else "manual"
        lines.append(
            f"{finding.severity.upper():6} {finding.rule_id}  "
            f"{finding.path}:{finding.line}:{finding.column + 1}  [{kind}; {fix}]"
        )
        lines.append(f"       {finding.target}() in {finding.function} — {finding.message}")
        if len(finding.evidence) > 1:
            chain = " -> ".join(f"{item.target}@{item.line}" for item in finding.evidence)
            lines.append(f"       evidence: {chain}")
    if len(report.findings) > max_findings:
        lines.append(f"... {len(report.findings) - max_findings} more finding(s) omitted")
    if not report.findings:
        lines.append("No selected findings. (This is not a proof that the code is non-blocking.)")
    return "\n".join(lines) + "\n"
