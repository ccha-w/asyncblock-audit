"""Validate study aggregates against raw reports and regenerate Markdown tables."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

STUDY = Path(__file__).resolve().parent
RESULTS = STUDY / "results"
EXTENSION = {"litestar", "pydantic", "tortoise-orm", "aiogram", "redis-py"}


def _rows() -> list[dict[str, str]]:
    with (RESULTS / "summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _aggregate(rows: list[dict[str, str]]) -> dict[str, object]:
    raw = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((RESULTS / "raw").glob("*.json"))
    ]
    prod = [finding for report in raw for finding in report["findings"] if not finding["is_test"]]
    tests = [finding for finding in prod if finding["is_test"]]
    for row in rows:
        report = next(report for report in raw if report["project"]["name"] == row["project"])
        prod_count = sum(not item["is_test"] for item in report["findings"])
        if prod_count != int(row["prod_findings"]):
            raise SystemExit(
                f"raw/summary mismatch for {row['project']}: {prod_count} != {row['prod_findings']}"
            )
    return {
        "projects": len(rows),
        "files_scanned": sum(int(row["files_scanned"]) for row in rows),
        "prod_findings": len(prod),
        "test_findings": sum(int(row["test_findings"]) for row in rows),
        "by_severity": dict(Counter(item["severity"] for item in prod)),
        "by_rule": dict(sorted(Counter(item["rule_id"] for item in prod).items())),
        "by_category": dict(sorted(Counter(item["category"] for item in prod).items())),
        "by_project": {row["project"]: int(row["prod_findings"]) for row in rows},
        "baseline_direct_calls": sum(int(row["baseline_direct_calls"]) for row in rows),
        "parse_errors": sum(int(row["parse_errors"]) for row in rows),
        "fixable": sum(int(row["fixable"]) for row in rows),
        "direct": sum(int(row["direct"]) for row in rows),
        "indirect": sum(int(row["indirect"]) for row in rows),
        "raw_projects": sorted(report["project"]["name"] for report in raw),
        "test_findings_sanity": len(tests),
    }


def _markdown(rows: list[dict[str, str]], aggregate: dict[str, object]) -> str:
    lines = [
        "# 自动生成的实证结果表",
        "",
        "由 `study/summarize_results.py` 从 `results/summary.csv` 与 `results/raw/*.json` 生成；",
        "不要手工修改本文件。",
        "",
        "## 总体",
        "",
        f"- 项目数：{aggregate['projects']}（16 个异步相关/混合项目 + 2 个同步对照）",
        f"- 扫描文件数（含测试）：{aggregate['files_scanned']}",
        f"- 生产路径发现：{aggregate['prod_findings']}；测试路径发现：{aggregate['test_findings']}",
        f"- 严重度：{aggregate['by_severity']}",
        f"- 报告规则：{aggregate['by_rule']}",
        f"- 直接 / 间接：{aggregate['direct']} / {aggregate['indirect']}；可自动修复：{aggregate['fixable']}",
        f"- 无作用域基线的直接目标调用：{aggregate['baseline_direct_calls']}",
        f"- 解析失败：{aggregate['parse_errors']}",
        "",
        "## 逐项目",
        "",
        "| 项目 | 组别 | 标签 | 文件数 | 生产发现 | 测试发现 | 高/中/低 | 直接/间接 | 基线直接调用 |",
        "|---|---|---|---:|---:|---:|---|---|---:|",
    ]
    for row in rows:
        lines.append(
            "| {repo} | {group} | `{tag}` | {files} | {prod} | {test} | {h}/{m}/{l} | {d}/{i} | {base} |".format(
                repo=row["repo"],
                group=row["group"],
                tag=row["tag"],
                files=row["files_scanned"],
                prod=row["prod_findings"],
                test=row["test_findings"],
                h=row["high"],
                m=row["medium"],
                l=row["low"],
                d=row["direct"],
                i=row["indirect"],
                base=row["baseline_direct_calls"],
            )
        )
    lines += ["", "## 初始样本与扩展样本", ""]
    for label, predicate in (
        ("初始 13 个项目", lambda name: name not in EXTENSION),
        ("扩展 5 个项目", lambda name: name in EXTENSION),
    ):
        subset = [row for row in rows if predicate(row["project"])]
        lines.append(
            f"- {label}：文件 {sum(int(row['files_scanned']) for row in subset)}，"
            f"生产发现 {sum(int(row['prod_findings']) for row in subset)}，"
            f"测试发现 {sum(int(row['test_findings']) for row in subset)}，"
            f"基线直接调用 {sum(int(row['baseline_direct_calls']) for row in subset)}。"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    rows = _rows()
    manifest = json.loads((STUDY / "corpus.json").read_text(encoding="utf-8"))
    manifest_names = {item["name"] for item in manifest["projects"]}
    if set(row["project"] for row in rows) != manifest_names:
        raise SystemExit("summary.csv and corpus.json list different projects")
    aggregate = _aggregate(rows)
    summary = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))
    expected_keys = (
        "projects",
        "files_scanned",
        "prod_findings",
        "test_findings",
        "baseline_direct_calls",
        "parse_errors",
        "fixable",
        "direct",
        "indirect",
    )
    for key in expected_keys:
        if aggregate[key] != summary[key]:
            raise SystemExit(f"summary.json mismatch for {key}: {aggregate[key]} != {summary[key]}")
    markdown = _markdown(rows, aggregate)
    (RESULTS / "markdown_tables.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
