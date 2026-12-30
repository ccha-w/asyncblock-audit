"""Conservative, LibCST-based auto-fix for blocking calls in async functions."""

from __future__ import annotations

import difflib
from dataclasses import dataclass

import libcst as cst
from libcst.helpers import get_full_name_for_node
from libcst.metadata import MetadataWrapper, PositionProvider

from .analyzer import ScanOptions, _finding_selected, analyze_source
from .models import Finding

_ASYNCIO_ALIAS = "_asyncblock_asyncio"


@dataclass(frozen=True, slots=True)
class FixResult:
    original: str
    fixed: str
    applied: tuple[Finding, ...] = ()
    skipped: tuple[tuple[str, str], ...] = ()
    error: str | None = None

    @property
    def changed(self) -> bool:
        return self.fixed != self.original


def _arg(value: cst.BaseExpression, *, comma: cst.Comma | None = None) -> cst.Arg:
    return cst.Arg(value=value, comma=comma or cst.MaybeSentinel.DEFAULT)


class _CallRewriter(cst.CSTTransformer):
    """Wrap selected calls as ``(await alias.to_thread(callee, *args, **kwargs))``."""

    METADATA_DEPENDENCIES = (PositionProvider,)

    def __init__(self, targets: dict[tuple[int, int], Finding]) -> None:
        super().__init__()
        self.targets = targets
        self.applied: set[tuple[int, int]] = set()

    def leave_Call(self, original_node: cst.Call, updated_node: cst.Call) -> cst.BaseExpression:
        start = self.get_metadata(PositionProvider, original_node).start
        key = (start.line, start.column)
        if key not in self.targets:
            return updated_node
        self.applied.add(key)
        to_thread = cst.Attribute(value=cst.Name(_ASYNCIO_ALIAS), attr=cst.Name("to_thread"))
        if updated_node.args:
            args = (
                _arg(
                    updated_node.func,
                    comma=cst.Comma(whitespace_after=cst.SimpleWhitespace(" ")),
                ),
                *updated_node.args,
            )
        else:
            args = (_arg(updated_node.func),)
        wrapped = updated_node.with_changes(
            func=to_thread,
            args=args,
            whitespace_after_func=cst.SimpleWhitespace(""),
            whitespace_before_args=cst.SimpleWhitespace(""),
        )
        # Parentheses make the await expression safe in any surrounding
        # expression (for example ``x = 1 + time.sleep(1)``).
        return cst.Await(expression=wrapped, lpar=[cst.LeftParen()], rpar=[cst.RightParen()])


def _is_docstring_statement(statement: cst.BaseStatement) -> bool:
    return (
        isinstance(statement, cst.SimpleStatementLine)
        and len(statement.body) == 1
        and isinstance(statement.body[0], cst.Expr)
        and isinstance(statement.body[0].value, (cst.SimpleString, cst.ConcatenatedString))
    )


def _is_future_statement(statement: cst.BaseStatement) -> bool:
    if not isinstance(statement, cst.SimpleStatementLine) or not statement.body:
        return False
    for small in statement.body:
        if not isinstance(small, cst.ImportFrom) or small.relative:
            return False
        if get_full_name_for_node(small.module) != "__future__":
            return False
    return True


def _has_tool_asyncio_binding(module: cst.Module) -> bool:
    for statement in module.body:
        if not isinstance(statement, cst.SimpleStatementLine):
            continue
        for small in statement.body:
            if not isinstance(small, cst.Import):
                continue
            for alias in small.names:
                if (
                    alias.evaluated_name == "asyncio"
                    and (alias.evaluated_alias or "asyncio") == _ASYNCIO_ALIAS
                ):
                    return True
    return False


def _inject_import(module: cst.Module) -> cst.Module:
    if _has_tool_asyncio_binding(module):
        return module
    body = list(module.body)
    index = 0
    if body and _is_docstring_statement(body[0]):
        index = 1
    while index < len(body) and _is_future_statement(body[index]):
        index += 1
    import_statement = cst.parse_statement(f"import asyncio as {_ASYNCIO_ALIAS}\n")
    body.insert(index, import_statement)
    return module.with_changes(body=body)


def _compiles(source: str, filename: str) -> bool:
    try:
        compile(source, filename, "exec", dont_inherit=True)
    except (SyntaxError, ValueError):
        return False
    return True


def fix_source(
    source: str,
    path: str = "<memory>",
    *,
    options: ScanOptions | None = None,
    is_test: bool = False,
) -> FixResult:
    """Return a fixed copy without modifying any file on disk.

    Only findings whose static context makes ``await`` valid and whose rule is
    fixable are rewritten. If the original source compiles under the current
    interpreter, the result must also compile; otherwise the whole file is
    left unchanged and the reason is returned in ``error``.
    """

    active_options = options or ScanOptions()
    findings = analyze_source(source, path=path, is_test=is_test)
    candidates = [
        finding
        for finding in findings
        if finding.fixable and _finding_selected(finding, active_options)
    ]
    if not candidates:
        return FixResult(original=source, fixed=source)

    targets: dict[tuple[int, int], Finding] = {}
    skipped: list[tuple[str, str]] = []
    for finding in candidates:
        key = (finding.line, finding.column)
        if key in targets:
            skipped.append((finding.fingerprint, "another fix already targets this call"))
        else:
            targets[key] = finding

    try:
        wrapper = MetadataWrapper(cst.parse_module(source), unsafe_skip_copy=True)
        rewriter = _CallRewriter(targets)
        updated_module = wrapper.visit(rewriter)
        fixed = _inject_import(updated_module).code
    except Exception as error:  # Transform should not make the CLI crash on one file.
        return FixResult(
            original=source,
            fixed=source,
            skipped=tuple(skipped),
            error=f"LibCST transform failed: {error}",
        )

    applied = tuple(targets[key] for key in sorted(rewriter.applied))
    if not applied:
        return FixResult(original=source, fixed=source, skipped=tuple(skipped))
    if _compiles(source, path) and not _compiles(fixed, path):
        return FixResult(
            original=source,
            fixed=source,
            skipped=tuple(skipped)
            + tuple((finding.fingerprint, "fixed source does not compile") for finding in applied),
            error="fixed source does not compile; no changes returned",
        )
    return FixResult(
        original=source,
        fixed=fixed,
        applied=applied,
        skipped=tuple(skipped),
    )


def unified_diff(result: FixResult, path: str) -> str:
    if not result.changed:
        return ""
    return "".join(
        difflib.unified_diff(
            result.original.splitlines(keepends=True),
            result.fixed.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        )
    )
