"""Fill report placeholders from study results and manual-review artefacts."""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from asyncblock.discovery import is_test_path  # noqa: E402

REPORT_DIR = ROOT / "docs" / "report"
TEMPLATE = REPORT_DIR / "report_template.md"
OUTPUT = REPORT_DIR / "AsyncBlock_课程大作业报告.md"


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _tokens() -> dict[str, object]:
    summary = json.loads((ROOT / "study" / "results" / "summary.json").read_text(encoding="utf-8"))
    rows = _csv(ROOT / "study" / "results" / "summary.csv")
    quality = json.loads((REPORT_DIR / "quality_metrics.json").read_text(encoding="utf-8"))
    review = json.loads(
        (ROOT / "study" / "results" / "manual_review_summary.json").read_text(encoding="utf-8")
    )
    raw_files = sorted((ROOT / "study" / "results" / "raw").glob("*.json"))
    production_file_count = 0
    for path in raw_files:
        report = json.loads(path.read_text(encoding="utf-8"))
        names = report["files"]
        production_file_count += sum(not is_test_path(name) for name in names)

    tokens: dict[str, object] = {
        "PROJECTS": summary["projects"],
        "ASYNC_PROJECTS": sum(row["group"] != "sync-control" for row in rows),
        "FILES": summary["files_scanned"],
        "PROD_FILES": production_file_count,
        "PROD": summary["prod_findings"],
        "TEST_FINDINGS": summary["test_findings"],
        "HIGH": summary["high"],
        "MEDIUM": summary["medium"],
        "LOW": summary["low"],
        "DIRECT": summary["direct"],
        "INDIRECT": summary["indirect"],
        "FIXABLE": summary["fixable"],
        "BASELINE": summary["baseline_direct_calls"],
        "PARSE_ERRORS": summary["parse_errors"],
        "TESTS": quality["tests"],
        "COVERAGE": quality["coverage_percent"],
        "ZERO_PROJECTS": sum(int(row["prod_findings"]) == 0 for row in rows),
        "FINDING_PROJECTS": sum(int(row["prod_findings"]) > 0 for row in rows),
        "TRUE_POSITIVE": review["decisions"].get("true_positive", 0),
        "SCOPE_LIBRARY": review["scopes"].get("library", 0),
        "SCOPE_EXAMPLE": review["scopes"].get("example", 0),
        "SCOPE_DOCS": review["scopes"].get("docs", 0),
        "SCOPE_BENCHMARK": review["scopes"].get("benchmark", 0),
        "LIBRARY_ACTIONABLE": review["library_actionable"],
    }
    baseline = int(summary["baseline_direct_calls"])
    prod = int(summary["prod_findings"])
    tokens["REDUCTION_PCT"] = f"{100 * (baseline - prod) / baseline:.1f}" if baseline else "0.0"
    for rule_id in ("ASB001", "ASB002", "ASB003", "ASB004", "ASB005"):
        tokens[rule_id] = summary["by_rule"].get(rule_id, 0)
    return tokens


def project_table() -> str:
    rows = _csv(ROOT / "study" / "results" / "summary.csv")
    lines = [
        "| 项目 | 组别 | 标签 | 文件数 | 生产 | 测试 | 高/中/低 | 基线 |",
        "|---|---|---|---:|---:|---:|---|---:|",
    ]
    for row in rows:
        group = "异步/混合" if row["group"] != "sync-control" else "同步对照"
        lines.append(
            f"| {row['repo']} | {group} | `{row['tag']}` | {row['files_scanned']} | "
            f"{row['prod_findings']} | {row['test_findings']} | "
            f"{row['high']}/{row['medium']}/{row['low']} | {row['baseline_direct_calls']} |"
        )
    lines += ["", ": 表 6-1 固定语料逐项目结果（生产=不是测试路径；基线=无作用域直接目标调用）"]
    return "\n".join(lines)


def findings_table() -> str:
    findings = _csv(ROOT / "study" / "results" / "production_findings.csv")
    reviews = _csv(ROOT / "study" / "manual_review.csv")
    review_map = {(row["project"], row["fingerprint"]): row for row in reviews}
    scope_label = {
        "library": "库内",
        "example": "示例",
        "docs": "文档",
        "benchmark": "基准",
    }
    lines = [
        "| 编号 | 规则/严重度 | 位置（项目 · 相对路径:行） | async 函数 → 目标 | 人工复核（用途 · 结论） |",
        "|---|---|---|---|---|",
    ]
    for index, item in enumerate(findings, 1):
        review = review_map.get((item["project"], item["fingerprint"]))
        if review is None:
            raise SystemExit(f"missing manual review for {item['project']}:{item['fingerprint']}")
        scope = scope_label.get(review["scope"], review["scope"])
        verdict = "准确" if review["decision"] == "true_positive" else "不成立"
        lines.append(
            f"| F{index} | {item['rule_id']} · {SEVERITY.get(item['severity'], item['severity'])} | "
            f"{item['project']} ·<br> `{item['path']}:{item['line']}` | "
            f"`{item['function']}` → `{item['target']}` | {scope} · {verdict} |"
        )
    lines += [
        "",
        f": 表 6-2 全部 {len(findings)} 条生产路径发现及人工复核（证据链完整结构见 raw JSON）",
    ]
    return "\n".join(lines)


SEVERITY = {"high": "高", "medium": "中", "low": "低"}


def fix_probe_table() -> str:
    path = ROOT / "study" / "results" / "fix_probe.json"
    if not path.exists():
        raise SystemExit("study/results/fix_probe.json is missing; run study/fix_probe.py first")
    probes = json.loads(path.read_text(encoding="utf-8"))
    lines = [
        "| 项目/文件 | 规则 | changed | applied | 可编译（原 / 修复后） | 重分析剩余 |",
        "|---|---|---:|---:|---|---:|",
    ]
    for probe in probes:
        rules = ", ".join(probe["rule_ids"])
        applied = len(probe["applied"])
        compile_state = (
            f"{probe['original_compiles']} / {probe['fixed_compiles']}"
            if probe["changed"]
            else f"{probe['original_compiles']}（未改写）"
        )
        lines.append(
            f"| {probe['project']} / `{probe['path']}` | {rules} | "
            f"{'是' if probe['changed'] else '否'} | {applied} | "
            f"{compile_state} | {probe['remaining_findings']} |"
        )
    lines += ["", ": 表 6-3 保守修复试验（结果写入 study/results/fix_probe.json）"]
    return "\n".join(lines)


def main() -> int:
    tokens = _tokens()
    tokens["PROJECT_TABLE"] = project_table()
    tokens["FINDINGS_TABLE"] = findings_table()
    tokens["FIX_PROBE_TABLE"] = fix_probe_table()
    text = TEMPLATE.read_text(encoding="utf-8")
    for key, value in tokens.items():
        text = text.replace("{{" + key + "}}", str(value))
    leftover = sorted(set(re.findall(r"\{\{([A-Z0-9_]+)\}\}", text)))
    if leftover:
        raise SystemExit(f"unresolved report tokens: {leftover}")
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUTPUT} with {len(tokens)} tokens")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
