from __future__ import annotations

import json
from pathlib import Path

from asyncblock.analyzer import scan_paths
from asyncblock.models import ParseError, ScanReport
from asyncblock.reporters import format_console, to_html, to_json, to_sarif


def _sample_report(tmp_path: Path) -> ScanReport:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text(
        (
            "import requests\n"
            "def helper(url):\n"
            "    return requests.get(url)\n"
            "async def fetch(url):\n"
            "    return helper(url)\n"
            "async def unsafe(url):\n"
            "    return f'<img src=x onerror=alert(1)> {requests.get(url)}'\n"
        ),
        encoding="utf-8",
    )
    return scan_paths([project])


def test_json_report_has_stable_contract_and_summary(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    data = json.loads(to_json(report))
    assert data["schema_version"] == "1.0"
    assert data["tool"]["name"] == "AsyncBlock"
    assert data["root"] == "."
    assert data["summary"]["findings"] == 2
    assert data["summary"]["by_severity"] == {"high": 2, "medium": 0, "low": 0}
    assert data["summary"]["by_kind"] == {"direct": 1, "indirect": 1}
    assert data["summary"]["fixable"] == 1
    assert data["files"] == ["app.py"]
    assert [item["rule_id"] for item in data["findings"]] == ["ASB005", "ASB002"]
    helper = data["findings"][0]
    assert helper["root_rule_id"] == "ASB002"
    assert [item["role"] for item in helper["evidence"]] == ["helper-call", "sink"]
    assert helper["fingerprint"]
    assert data["findings"][1]["fixable"] is False


def test_sarif_report_maps_rules_levels_columns_and_related_locations(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    data = json.loads(to_sarif(report))
    assert data["version"] == "2.1.0"
    assert data["$schema"].endswith("sarif-schema-2.1.0.json")
    run = data["runs"][0]
    assert run["columnKind"] == "unicodeCodePoints"
    assert [rule["id"] for rule in run["tool"]["driver"]["rules"]] == ["ASB005", "ASB002"]
    assert run["tool"]["driver"]["name"] == "AsyncBlock"
    assert [result["ruleId"] for result in run["results"]] == ["ASB005", "ASB002"]
    assert [result["level"] for result in run["results"]] == ["error", "error"]
    helper_result, direct_result = run["results"]
    assert helper_result["ruleIndex"] == 0
    assert helper_result["partialFingerprints"]["asyncblock/v1"]
    assert helper_result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"] == "app.py"
    assert helper_result["locations"][0]["physicalLocation"]["region"]["startLine"] == 5
    assert helper_result["locations"][0]["physicalLocation"]["region"]["startColumn"] >= 1
    related = helper_result["relatedLocations"]
    assert related and related[0]["id"] == 2
    assert related[0]["physicalLocation"]["region"]["startLine"] == 3
    assert "relatedLocations" not in direct_result
    assert direct_result["properties"]["fixable"] is False
    assert run["artifacts"] == [{"location": {"uri": "app.py"}}]


def test_sarif_handles_empty_report() -> None:
    data = json.loads(to_sarif(ScanReport()))
    run = data["runs"][0]
    assert run["results"] == []
    assert run["tool"]["driver"]["rules"] == []
    assert run["artifacts"] == []


def test_html_report_is_standalone_escaped_and_includes_evidence(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    html = to_html(report, title="<Unsafe & title>", subtitle="sub <script>alert(1)</script>")
    assert "<!doctype html>" in html
    assert 'lang="zh-CN"' in html
    assert "&lt;Unsafe &amp; title&gt;" in html
    assert "<script>alert(1)</script>" not in html
    assert "<img src=x onerror=alert(1)>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "查看证据链（2 跳）" in html
    assert 'id="severity"' in html and 'id="rule"' in html and 'id="search"' in html
    assert '<link rel="stylesheet"' not in html
    assert "https://" not in html
    assert html.count('class="finding ') == 2
    assert 'data-severity="high"' in html
    assert "2 / 2 条" in html


def test_html_report_no_findings_and_parse_errors() -> None:
    report = ScanReport(
        files=["good.py"],
        files_scanned=2,
        files_skipped=1,
        parse_errors=[ParseError("bad.py", "invalid <syntax>")],
    )
    html = to_html(report)
    assert "未能解析的文件" in html
    assert "invalid &lt;syntax&gt;" in html
    assert "No findings" not in html
    assert 'class="finding ' not in html
    assert "本次审计没有发现" in html
    assert "本次没有命中规则" in html


def test_console_output_summarizes_and_truncates(tmp_path: Path) -> None:
    report = _sample_report(tmp_path)
    console = format_console(report, max_findings=1)
    assert "2 finding(s) in 1 file(s)" in console
    assert "high 2  medium 0  low 0" in console
    assert "ASB005" in console
    assert "ASB002" not in console.split("evidence:")[-1]
    assert "1 more finding(s) omitted" in console
    assert "helper -> ASB002" in console
    clean = format_console(ScanReport())
    assert "No selected findings" in clean
    with_errors = format_console(
        ScanReport(
            parse_errors=[ParseError(f"f{i}.py", "bad\nmore") for i in range(7)],
            files_scanned=7,
        )
    )
    assert "Parse errors:" in with_errors
    assert "2 more" in with_errors
    assert "more" in with_errors
