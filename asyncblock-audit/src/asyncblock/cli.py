"""Command-line interface for AsyncBlock."""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from ._version import __version__
from .analyzer import ScanOptions, read_python_source, scan_paths
from .config import ConfigError, ToolConfig, load_config
from .discovery import DiscoveryError, discover_files, is_test_path
from .fixer import fix_source, unified_diff
from .models import finding_at_or_above
from .reporters import format_console, to_html, to_json, to_sarif
from .rules import RULES, SEVERITIES, expand_selectors


class _UseError(ValueError):
    """A CLI value that is syntactically valid but semantically wrong."""


def _csv(values: list[str] | None) -> list[str]:
    result: list[str] = []
    for value in values or []:
        result.extend(piece.strip() for piece in value.split(",") if piece.strip())
    return result


def _selectors(
    values: list[str] | None, *, fallback: frozenset[str], option: str
) -> frozenset[str]:
    if values is None:
        return fallback
    expanded = _csv(values)
    if not expanded:
        raise _UseError(f"{option} requires at least one rule id or category")
    try:
        return expand_selectors(expanded)
    except ValueError as error:
        raise _UseError(str(error)) from error


def _merged_options(args: argparse.Namespace, config: ToolConfig) -> tuple[ScanOptions, str]:
    select = _selectors(args.select, fallback=config.select, option="--select")
    ignore = _selectors(args.ignore, fallback=config.ignore, option="--ignore")
    include_tests = config.include_tests if args.include_tests is None else bool(args.include_tests)
    excludes = (*config.exclude, *_csv(args.exclude))
    min_severity = args.min_severity or config.min_severity
    if min_severity not in SEVERITIES:
        raise _UseError("--min-severity must be low, medium or high")
    fail_on = getattr(args, "fail_on", None) or config.fail_on
    options = ScanOptions(
        include_tests=include_tests,
        excludes=excludes,
        select=select,
        ignore=ignore,
        min_severity=min_severity,
    )
    return options, fail_on


def _add_scan_options(parser: argparse.ArgumentParser, *, include_fail_on: bool) -> None:
    parser.add_argument("--config", help="path to a pyproject.toml with [tool.asyncblock]")
    parser.add_argument(
        "--select",
        action="append",
        metavar="RULES",
        help="rule ids/categories (comma separated; repeatable)",
    )
    parser.add_argument(
        "--ignore", action="append", metavar="RULES", help="rule ids/categories to suppress"
    )
    test_group = parser.add_mutually_exclusive_group()
    test_group.add_argument(
        "--include-tests", dest="include_tests", action="store_true", default=None
    )
    test_group.add_argument("--exclude-tests", dest="include_tests", action="store_false")
    parser.add_argument(
        "--exclude", action="append", metavar="GLOB", help="extra path glob to exclude"
    )
    parser.add_argument("--min-severity", choices=SEVERITIES)
    if include_fail_on:
        parser.add_argument(
            "--fail-on", choices=(*SEVERITIES, "never"), help="exit 1 at this severity"
        )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="asyncblock",
        description="Scope-aware static audit for blocking calls inside Python async functions.",
    )
    parser.add_argument("--version", action="version", version=f"asyncblock {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan a file or directory and report findings")
    scan.add_argument("paths", nargs="*", help="files/directories (default: current directory)")
    scan.add_argument("--format", choices=("table", "json", "sarif", "html"), default="table")
    scan.add_argument(
        "--output", type=Path, metavar="FILE", help="write the report to a UTF-8 file"
    )
    _add_scan_options(scan, include_fail_on=True)

    fix = sub.add_parser("fix", help="preview or apply safe auto-fixes for supported rules")
    fix.add_argument("paths", nargs="*", help="files/directories (default: current directory)")
    action = fix.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true", help="write fixed files in place")
    action.add_argument("--check", action="store_true", help="exit 1 if a rewrite would be needed")
    _add_scan_options(fix, include_fail_on=False)

    rules = sub.add_parser("rules", help="list rules or explain one rule")
    rules.add_argument("rule_id", nargs="?")
    rules.add_argument("--format", choices=("table", "json"), default="table")
    return parser


def _write_output(text: str, output: Path | None) -> None:
    if output is None:
        with contextlib.suppress(AttributeError, ValueError):
            sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def _cmd_scan(args: argparse.Namespace, config: ToolConfig) -> int:
    options, fail_on = _merged_options(args, config)
    report = scan_paths(args.paths or ["."], options)
    if args.format == "json":
        output = to_json(report)
    elif args.format == "sarif":
        output = to_sarif(report)
    elif args.format == "html":
        output = to_html(report)
    else:
        output = format_console(report)
    _write_output(output, args.output)
    if args.format == "table" and args.output is not None:
        print(f"Wrote {args.output} ({len(report.findings)} finding(s)).")
    return 1 if any(finding_at_or_above(item, fail_on) for item in report.findings) else 0


def _cmd_fix(args: argparse.Namespace, config: ToolConfig) -> int:
    options, _ = _merged_options(args, config)
    root, files, _ = discover_files(
        args.paths or ["."],
        include_tests=options.include_tests,
        excludes=options.excludes,
    )
    changed = 0
    errors = 0
    for file_path in files:
        relative = file_path.relative_to(root).as_posix()
        try:
            source, encoding = read_python_source(file_path)
            result = fix_source(
                source,
                path=relative,
                options=options,
                is_test=is_test_path(relative),
            )
        except Exception as error:
            errors += 1
            print(f"! {relative}: {error}", file=sys.stderr)
            continue
        if result.error:
            errors += 1
            print(f"! {relative}: {result.error}", file=sys.stderr)
        for fingerprint, reason in result.skipped:
            print(f"  skipped {relative} [{fingerprint}]: {reason}", file=sys.stderr)
        if not result.changed:
            continue
        changed += 1
        _write_output(unified_diff(result, relative), None)
        if args.write:
            with file_path.open("w", encoding=encoding, newline="") as stream:
                stream.write(result.fixed)
            print(f"Fixed {relative}: {len(result.applied)} finding(s).")
    if changed == 0:
        print("No auto-fixable findings.")
    elif args.write:
        print(f"Wrote {changed} file(s).")
    elif args.check:
        print(f"{changed} file(s) would be rewritten.")
    if errors:
        return 2
    if args.check and changed:
        return 1
    return 0


def _rule_dict(rule: dict[str, Any]) -> str:
    lines = [
        f"{rule['id']}  [{rule['severity']}]  {rule['title']}",
        f"  slug: {rule['slug']}  category: {rule['category']}  fixable: {rule['fixable']}",
        f"  {rule['description']}",
    ]
    if rule["targets"]:
        lines.append("  targets: " + ", ".join(rule["targets"]))
    lines.append(f"  guidance: {rule['guidance']}")
    return "\n".join(lines)


def _cmd_rules(args: argparse.Namespace) -> int:
    if args.rule_id:
        try:
            selected = expand_selectors([args.rule_id])
        except ValueError as error:
            raise _UseError(str(error)) from error
    else:
        selected = frozenset(RULES)
    rules = [asdict(rule) for rule in RULES.values() if rule.id in selected]
    if args.format == "json":
        print(json.dumps({"rules": rules}, ensure_ascii=False, indent=2))
    else:
        print("\n\n".join(_rule_dict(rule) for rule in rules))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "rules":
            return _cmd_rules(args)
        config = load_config(args.config)
        if args.command == "scan":
            return _cmd_scan(args, config)
        if args.command == "fix":
            return _cmd_fix(args, config)
        raise _UseError(f"unknown command: {args.command}")
    except (ConfigError, DiscoveryError, _UseError) as error:
        print(f"asyncblock: error: {error}", file=sys.stderr)
        return 2
