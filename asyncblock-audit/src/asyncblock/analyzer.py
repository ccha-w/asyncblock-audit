"""Scope-aware LibCST analyzer for blocking calls on async execution paths."""

from __future__ import annotations

import hashlib
import io
import re
import tokenize
from collections import defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import libcst as cst
from libcst.helpers import get_full_name_for_node
from libcst.metadata import MetadataWrapper, PositionProvider

from .discovery import discover_files, is_test_path
from .models import SEVERITY_ORDER, Evidence, Finding, ParseError, ScanReport, finding_sort_key
from .rules import RULES, TARGET_RULES, Rule

_NOQA_RE = re.compile(r"#\s*noqa\b(?:\s*:\s*([A-Za-z0-9_,\s-]+))?", re.IGNORECASE)
_RULE_CODE_RE = re.compile(r"^ASB\d{3}$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ScanOptions:
    """Options that affect discovery and which analyzed findings are retained."""

    include_tests: bool = False
    excludes: tuple[str, ...] = ()
    select: frozenset[str] | None = None
    ignore: frozenset[str] = frozenset()
    min_severity: str = "low"


@dataclass(frozen=True, slots=True)
class _Scope:
    kind: str
    name: str
    qualname: str
    is_async: bool = False
    first_param: str | None = None


@dataclass(frozen=True, slots=True)
class _FunctionInfo:
    qualname: str
    name: str
    is_async: bool
    line: int


@dataclass(frozen=True, slots=True)
class _RawCall:
    node: cst.Call
    scopes: tuple[_Scope, ...]
    line: int
    column: int
    end_line: int
    end_column: int
    awaited: bool
    fix_blocked: bool


@dataclass(slots=True)
class _Site:
    raw: _RawCall
    context_scope: _Scope | None
    local_callee: str | None
    target: str | None
    rule: Rule | None
    awaited: bool
    fix_blocked: bool
    in_class_body: bool
    direct_suppressed: bool = False

    @property
    def active_async(self) -> bool:
        return bool(
            self.context_scope
            and self.context_scope.kind == "function"
            and self.context_scope.is_async
        )

    @property
    def function(self) -> str:
        return self.context_scope.qualname if self.context_scope else "<module>"

    @property
    def line(self) -> int:
        return self.raw.line

    @property
    def column(self) -> int:
        return self.raw.column

    @property
    def end_line(self) -> int:
        return self.raw.end_line

    @property
    def end_column(self) -> int:
        return self.raw.end_column


class _ImportCollector(cst.CSTVisitor):
    def __init__(self) -> None:
        self.aliases: dict[str, str] = {}

    def visit_Import(self, node: cst.Import) -> None:
        for alias in node.names:
            raw = alias.evaluated_name
            if not raw:
                continue
            if alias.evaluated_alias:
                self.aliases[alias.evaluated_alias] = raw
            else:
                root = raw.split(".")[0]
                self.aliases[root] = root

    def visit_ImportFrom(self, node: cst.ImportFrom) -> None:
        if node.relative or node.module is None:
            return
        module = get_full_name_for_node(node.module)
        if not module:
            return
        if isinstance(node.names, cst.ImportStar):
            return
        for alias in node.names:
            name = alias.evaluated_name
            local = alias.evaluated_alias or name
            self.aliases[local] = f"{module}.{name}"


class _NoqaMap:
    """Line-indexed ``# noqa`` directives parsed from real comment tokens."""

    def __init__(self, source: str) -> None:
        self._all: set[int] = set()
        self._codes: dict[int, set[str]] = defaultdict(set)
        try:
            tokens = tokenize.generate_tokens(io.StringIO(source).readline)
            for token in tokens:
                if token.type != tokenize.COMMENT:
                    continue
                match = _NOQA_RE.search(token.string)
                if not match:
                    continue
                line = token.start[0]
                captured = match.group(1)
                if captured:
                    codes = {
                        piece.upper()
                        for piece in re.split(r"[\s,]+", captured)
                        if _RULE_CODE_RE.match(piece)
                    }
                    if codes:
                        self._codes[line].update(codes)
                        continue
                self._all.add(line)
        except (tokenize.TokenError, IndentationError):
            # The parser normally rejects these files first. A conservative
            # fallback keeps comment handling usable for Python 3.12+ syntax
            # that may tokenize unusually on an older interpreter.
            for number, line in enumerate(source.splitlines(), 1):
                match = _NOQA_RE.search(line)
                if not match:
                    continue
                captured = match.group(1)
                codes = (
                    {
                        piece.upper()
                        for piece in re.split(r"[\s,]+", captured)
                        if _RULE_CODE_RE.match(piece)
                    }
                    if captured
                    else set()
                )
                if codes:
                    self._codes[number].update(codes)
                else:
                    self._all.add(number)

    def suppresses(self, line: int, codes: Iterable[str]) -> bool:
        if line in self._all:
            return True
        return bool(set(codes) & self._codes.get(line, set()))


def _child_qualname(scopes: tuple[_Scope, ...], name: str) -> str:
    if not scopes:
        return name
    return f"{scopes[-1].qualname}.{name}"


def _iter_params(params: cst.Parameters | cst.MaybeSentinel | None) -> Iterator[cst.Param]:
    if not isinstance(params, cst.Parameters):
        return
    for param in (*params.posonly_params, *params.params, *params.kwonly_params):
        if isinstance(param, cst.Param):
            yield param
    if isinstance(params.star_arg, cst.Param):
        yield params.star_arg
    if isinstance(params.star_kwarg, cst.Param):
        yield params.star_kwarg


def _first_param(params: cst.Parameters | cst.MaybeSentinel | None) -> str | None:
    if not isinstance(params, cst.Parameters):
        return None
    if params.posonly_params:
        return params.posonly_params[0].name.value
    if params.params:
        return params.params[0].name.value
    return None


def _dotted_path(node: cst.BaseExpression, aliases: dict[str, str]) -> str | None:
    if isinstance(node, cst.Name):
        return aliases.get(node.value)
    if isinstance(node, cst.Attribute):
        base = _dotted_path(node.value, aliases)
        if base:
            return f"{base}.{node.attr.value}"
    return None


def _resolve_direct_target(func: cst.BaseExpression, aliases: dict[str, str]) -> str | None:
    if isinstance(func, cst.Name):
        if func.value in aliases:
            return aliases[func.value]
        if func.value == "open":
            return "builtins.open"
        return None
    if isinstance(func, cst.Attribute):
        return _dotted_path(func, aliases)
    return None


def _nearest_scope(scopes: tuple[_Scope, ...], kinds: set[str]) -> tuple[int, _Scope] | None:
    for index in range(len(scopes) - 1, -1, -1):
        if scopes[index].kind in kinds:
            return index, scopes[index]
    return None


def _lexical_function_candidates(name: str, scopes: tuple[_Scope, ...]) -> list[str]:
    candidates: list[str] = []
    for scope in reversed(scopes):
        if scope.kind == "function":
            candidates.append(f"{scope.qualname}.{name}")
    if scopes and scopes[-1].kind == "class":
        candidates.append(f"{scopes[-1].qualname}.{name}")
    candidates.append(name)
    return list(dict.fromkeys(candidates))


def _local_callee(
    func: cst.BaseExpression,
    scopes: tuple[_Scope, ...],
    functions: dict[str, _FunctionInfo],
    aliases: dict[str, str],
) -> str | None:
    if isinstance(func, cst.Name):
        if func.value in aliases:
            return None
        for candidate in _lexical_function_candidates(func.value, scopes):
            if candidate in functions:
                return candidate
        return None
    if isinstance(func, cst.Attribute) and isinstance(func.value, cst.Name):
        base = func.value.value
        if base in aliases:
            return None
        # Support self.helper()/cls.helper() without pretending to know the
        # dynamic type of arbitrary objects.
        has_matching_method_receiver = any(
            scope.kind == "function" and scope.first_param == base for scope in scopes
        )
        if not has_matching_method_receiver:
            return None
        class_scope = next((scope for scope in reversed(scopes) if scope.kind == "class"), None)
        if class_scope is None:
            return None
        candidate = f"{class_scope.qualname}.{func.attr.value}"
        if candidate in functions:
            return candidate
    return None


class _Walker:
    def __init__(
        self,
        module: cst.Module,
        positions: dict[cst.CSTNode, object],
        aliases: dict[str, str],
    ) -> None:
        self.module = module
        self.positions = positions
        self.aliases = aliases
        self.functions: dict[str, _FunctionInfo] = {}
        self.raw_calls: list[_RawCall] = []

    def walk(
        self,
        node: cst.CSTNode,
        scopes: tuple[_Scope, ...] = (),
        parent: cst.CSTNode | None = None,
        fix_blocked: bool = False,
    ) -> None:
        if isinstance(node, cst.FunctionDef):
            self._walk_function(node, scopes, fix_blocked)
            return
        if isinstance(node, cst.Lambda):
            self._walk_lambda(node, scopes, fix_blocked)
            return
        if isinstance(node, cst.ClassDef):
            self._walk_class(node, scopes, fix_blocked)
            return
        if isinstance(node, cst.FormattedString):
            for child in node.children:
                self.walk(child, scopes, parent=node, fix_blocked=True)
            return
        if isinstance(node, cst.Call):
            self._record_call(node, scopes, parent, fix_blocked)
        for child in node.children:
            self.walk(child, scopes, parent=node, fix_blocked=fix_blocked)

    def _walk_parameter_header(
        self,
        params: cst.Parameters | cst.MaybeSentinel,
        returns: cst.Annotation | None,
        type_parameters: cst.TypeParameters | None,
        scopes: tuple[_Scope, ...],
        fix_blocked: bool,
    ) -> None:
        for param in _iter_params(params):
            if param.default is not None:
                self.walk(param.default, scopes, parent=param, fix_blocked=fix_blocked)
            if param.annotation is not None:
                self.walk(param.annotation, scopes, parent=param, fix_blocked=fix_blocked)
        if returns is not None:
            self.walk(returns, scopes, parent=None, fix_blocked=fix_blocked)
        if type_parameters is not None:
            self.walk(type_parameters, scopes, parent=None, fix_blocked=fix_blocked)

    def _walk_function(
        self,
        node: cst.FunctionDef,
        scopes: tuple[_Scope, ...],
        fix_blocked: bool,
    ) -> None:
        # Decorators, defaults and annotations execute in the enclosing scope.
        for decorator in node.decorators:
            self.walk(decorator, scopes, parent=node, fix_blocked=fix_blocked)
        self._walk_parameter_header(
            node.params,
            node.returns,
            getattr(node, "type_parameters", None),
            scopes,
            fix_blocked,
        )
        qualname = _child_qualname(scopes, node.name.value)
        scope = _Scope(
            kind="function",
            name=node.name.value,
            qualname=qualname,
            is_async=node.asynchronous is not None,
            first_param=_first_param(node.params),
        )
        position = self.positions.get(node)
        line = getattr(getattr(position, "start", None), "line", 0)
        self.functions[qualname] = _FunctionInfo(
            qualname=qualname,
            name=node.name.value,
            is_async=scope.is_async,
            line=line,
        )
        self.walk(node.body, (*scopes, scope), parent=node, fix_blocked=fix_blocked)

    def _walk_lambda(
        self,
        node: cst.Lambda,
        scopes: tuple[_Scope, ...],
        fix_blocked: bool,
    ) -> None:
        self._walk_parameter_header(node.params, None, None, scopes, fix_blocked)
        scope = _Scope(
            kind="lambda",
            name="<lambda>",
            qualname=_child_qualname(scopes, "<lambda>"),
            is_async=False,
        )
        self.walk(node.body, (*scopes, scope), parent=node, fix_blocked=fix_blocked)

    def _walk_class(
        self,
        node: cst.ClassDef,
        scopes: tuple[_Scope, ...],
        fix_blocked: bool,
    ) -> None:
        for decorator in node.decorators:
            self.walk(decorator, scopes, parent=node, fix_blocked=fix_blocked)
        for base in node.bases:
            self.walk(base, scopes, parent=node, fix_blocked=fix_blocked)
        for keyword in node.keywords:
            self.walk(keyword, scopes, parent=node, fix_blocked=fix_blocked)
        type_parameters = getattr(node, "type_parameters", None)
        if type_parameters is not None:
            self.walk(type_parameters, scopes, parent=node, fix_blocked=fix_blocked)
        scope = _Scope(
            kind="class",
            name=node.name.value,
            qualname=_child_qualname(scopes, node.name.value),
        )
        self.walk(node.body, (*scopes, scope), parent=node, fix_blocked=fix_blocked)

    def _record_call(
        self,
        node: cst.Call,
        scopes: tuple[_Scope, ...],
        parent: cst.CSTNode | None,
        fix_blocked: bool,
    ) -> None:
        position = self.positions.get(node)
        if position is None:
            return
        start = position.start
        end = position.end
        self.raw_calls.append(
            _RawCall(
                node=node,
                scopes=scopes,
                line=start.line,
                column=start.column,
                end_line=end.line,
                end_column=end.column,
                awaited=isinstance(parent, cst.Await),
                fix_blocked=fix_blocked,
            )
        )


def read_python_source(path: Path) -> tuple[str, str]:
    """Decode a Python file using its PEP 263 cookie/BOM."""

    with path.open("rb") as stream:
        encoding, _ = tokenize.detect_encoding(stream.readline)
    return path.read_text(encoding=encoding), encoding


def _snippet(lines: list[str], line: int, limit: int = 240) -> str:
    if not (1 <= line <= len(lines)):
        return ""
    text = lines[line - 1].strip()
    if len(text) > limit:
        return text[: limit - 3] + "..."
    return text


def _evidence(site: _Site, lines: list[str], role: str, rule_id: str, target: str) -> Evidence:
    return Evidence(
        role=role,
        function=site.function,
        target=target,
        rule_id=rule_id,
        line=site.line,
        column=site.column,
        end_line=site.end_line,
        end_column=site.end_column,
        snippet=_snippet(lines, site.line),
    )


def _classify_sites(
    raw_calls: list[_RawCall],
    functions: dict[str, _FunctionInfo],
    aliases: dict[str, str],
) -> list[_Site]:
    sites: list[_Site] = []
    for raw in raw_calls:
        nearest = _nearest_scope(raw.scopes, {"function", "lambda"})
        context_scope: _Scope | None = None
        if nearest is not None and nearest[1].kind == "function":
            context_scope = nearest[1]
        in_class_body = False
        if nearest is not None:
            in_class_body = any(scope.kind == "class" for scope in raw.scopes[nearest[0] + 1 :])
        local = _local_callee(raw.node.func, raw.scopes, functions, aliases)
        target = None if local else _resolve_direct_target(raw.node.func, aliases)
        rule = TARGET_RULES.get(target) if target else None
        sites.append(
            _Site(
                raw=raw,
                context_scope=context_scope,
                local_callee=local,
                target=target,
                rule=rule,
                awaited=raw.awaited,
                fix_blocked=raw.fix_blocked,
                in_class_body=in_class_body,
            )
        )
    return sites


def _can_fix(site: _Site, rule: Rule) -> bool:
    return bool(
        rule.fixable and not site.awaited and not site.in_class_body and not site.fix_blocked
    )


def analyze_source(source: str, path: str = "<memory>", is_test: bool = False) -> list[Finding]:
    """Analyze one source string and return findings sorted by location.

    Parse errors from LibCST are allowed to propagate to callers that want to
    report them; :func:`scan_paths` catches and records them.
    """

    module = cst.parse_module(source)
    wrapper = MetadataWrapper(module, unsafe_skip_copy=True)
    positions = wrapper.resolve(PositionProvider)
    import_collector = _ImportCollector()
    module.visit(import_collector)
    aliases = import_collector.aliases
    walker = _Walker(module, positions, aliases)
    walker.walk(module)
    sites = _classify_sites(walker.raw_calls, walker.functions, aliases)
    noqa = _NoqaMap(source)
    lines = source.splitlines()
    findings: list[Finding] = []
    direct_hits_by_function: dict[str, list[tuple[_Site, Rule]]] = defaultdict(list)
    local_calls_by_function: dict[str, list[_Site]] = defaultdict(list)

    for site in sites:
        if site.context_scope is None:
            continue
        if site.rule is not None:
            site.direct_suppressed = noqa.suppresses(site.line, {site.rule.id})
        if site.rule is not None and not site.direct_suppressed:
            if site.active_async:
                rule = site.rule
                findings.append(
                    Finding(
                        rule_id=rule.id,
                        root_rule_id=rule.id,
                        category=rule.category,
                        severity=rule.severity,
                        confidence=rule.confidence,
                        message=(
                            f"Blocking call {site.target}() inside async function "
                            f"{site.function} pauses the event-loop thread."
                        ),
                        path=path,
                        line=site.line,
                        column=site.column,
                        end_line=site.end_line,
                        end_column=site.end_column,
                        function=site.function,
                        target=site.target or "",
                        snippet=_snippet(lines, site.line),
                        is_test=is_test,
                        direct=True,
                        fixable=_can_fix(site, rule),
                        fingerprint="",
                        evidence=(_evidence(site, lines, "sink", rule.id, site.target or ""),),
                    )
                )
            if not site.context_scope.is_async:
                direct_hits_by_function[site.function].append((site, site.rule))
        if site.local_callee is not None and site.local_callee in walker.functions:
            local_calls_by_function[site.function].append(site)

    helper_cache: dict[str, list[list[tuple[_Site, Rule | None]]]] = {}

    def helper_paths(callee: str, seen: frozenset[str]) -> list[list[tuple[_Site, Rule | None]]]:
        if not seen and callee in helper_cache:
            return helper_cache[callee]
        found: list[list[tuple[_Site, Rule | None]]] = []
        for sink_site, sink_rule in direct_hits_by_function.get(callee, []):
            found.append([(sink_site, sink_rule)])
        for edge in local_calls_by_function.get(callee, []):
            next_callee = edge.local_callee
            if next_callee is None or next_callee in seen or next_callee not in walker.functions:
                continue
            next_info = walker.functions[next_callee]
            if next_info.is_async:
                continue
            for tail in helper_paths(next_callee, seen | {next_callee}):
                found.append([(edge, None), *tail])
                if len(found) >= 32:
                    break
            if len(found) >= 32:
                break
        if not seen:
            helper_cache[callee] = found
        return found

    def path_rank(item: list[tuple[_Site, Rule | None]]) -> tuple[int, int, int, int]:
        root = item[-1][1]
        assert root is not None
        return (
            -SEVERITY_ORDER.get(root.severity, 0),
            len(item),
            item[-1][0].line,
            item[-1][0].column,
        )

    for site in sites:
        if not site.active_async or site.local_callee is None or site.rule is not None:
            continue
        callee = site.local_callee
        info = walker.functions.get(callee)
        if info is None or info.is_async:
            continue
        paths = helper_paths(callee, frozenset({callee}))
        if not paths:
            continue
        best = sorted(paths, key=path_rank)[0]
        root_rule = best[-1][1]
        assert root_rule is not None
        if noqa.suppresses(site.line, {"ASB005", root_rule.id}):
            continue
        evidence: list[Evidence] = [
            _evidence(site, lines, "helper-call", "ASB005", site.local_callee or "")
        ]
        for step_site, step_rule in best:
            if step_rule is None:
                evidence.append(
                    _evidence(
                        step_site, lines, "helper-call", "ASB005", step_site.local_callee or ""
                    )
                )
            else:
                evidence.append(
                    _evidence(step_site, lines, "sink", step_rule.id, step_site.target or "")
                )
        helper_chain = [site.local_callee]
        for step_site, step_rule in best:
            helper_chain.append(
                (step_site.target or "")
                if step_rule is not None
                else (step_site.local_callee or "")
            )
        helper_rule = RULES["ASB005"]
        root_target = best[-1][0].target or root_rule.targets[0]
        findings.append(
            Finding(
                rule_id=helper_rule.id,
                root_rule_id=root_rule.id,
                category=helper_rule.category,
                severity=root_rule.severity,
                confidence="medium",
                message=(
                    f"Async function {site.function} reaches blocking {root_target}() "
                    f"through synchronous helper chain {' -> '.join(helper_chain)}."
                ),
                path=path,
                line=site.line,
                column=site.column,
                end_line=site.end_line,
                end_column=site.end_column,
                function=site.function,
                target=site.local_callee,
                snippet=_snippet(lines, site.line),
                is_test=is_test,
                direct=False,
                fixable=_can_fix(site, helper_rule),
                fingerprint="",
                evidence=tuple(evidence),
            )
        )

    findings.sort(key=finding_sort_key)
    ordinals: dict[tuple[str, str, str, str, str], int] = defaultdict(int)
    fingerprinted: list[Finding] = []
    for finding in findings:
        key = (
            finding.path,
            finding.rule_id,
            finding.root_rule_id,
            finding.function,
            finding.target,
        )
        ordinal = ordinals[key]
        ordinals[key] += 1
        digest = hashlib.sha256(
            "\0".join(
                [
                    finding.path,
                    finding.rule_id,
                    finding.root_rule_id,
                    finding.function,
                    finding.target,
                    str(ordinal),
                ]
            ).encode("utf-8")
        ).hexdigest()[:16]
        fingerprinted.append(replace(finding, fingerprint=digest))
    fingerprinted.sort(key=finding_sort_key)
    return fingerprinted


def _finding_selected(finding: Finding, options: ScanOptions) -> bool:
    selected = options.select if options.select is not None else frozenset(RULES)
    codes = {finding.rule_id, finding.root_rule_id}
    if not (codes & selected) or codes & options.ignore:
        return False
    return SEVERITY_ORDER.get(finding.severity, 0) >= SEVERITY_ORDER.get(
        options.min_severity, SEVERITY_ORDER["low"]
    )


def scan_paths(
    paths: Sequence[str | Path] | None,
    options: ScanOptions | None = None,
) -> ScanReport:
    """Discover Python files, analyze them and return a deterministic report."""

    active_options = options or ScanOptions()
    root, files, skipped = discover_files(
        paths,
        include_tests=active_options.include_tests,
        excludes=active_options.excludes,
    )
    report = ScanReport(files_scanned=len(files), files_skipped=skipped)
    for file_path in files:
        relative = file_path.relative_to(root).as_posix()
        report.files.append(relative)
        try:
            source, _ = read_python_source(file_path)
            findings = analyze_source(source, path=relative, is_test=is_test_path(relative))
        except Exception as error:  # Parse and decoding errors belong in the report.
            report.parse_errors.append(ParseError(path=relative, message=str(error)))
            continue
        report.findings.extend(
            finding for finding in findings if _finding_selected(finding, active_options)
        )
    report.findings.sort(key=finding_sort_key)
    return report
