"""A deliberately scope-agnostic baseline used only for comparison in the study.

It resolves imports and blocking targets in the same way as AsyncBlock, then
counts every direct target call in production files regardless of whether it is
inside an async function, awaits to_thread(), or carries ``# noqa``. It does not
perform helper propagation. This isolates the contribution of scope,
offloading, suppression, and helper-path reasoning without pretending to be a
complete competing linter.
"""

from __future__ import annotations

from pathlib import Path

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

from asyncblock.analyzer import (
    _classify_sites,
    _ImportCollector,
    _Walker,
    read_python_source,
)
from asyncblock.discovery import discover_files


def scope_agnostic_direct_calls(root: Path) -> dict[str, int]:
    resolved_root, files, _ = discover_files([root], include_tests=False)
    calls = 0
    parse_errors = 0
    for file_path in files:
        try:
            source, _ = read_python_source(file_path)
            module = cst.parse_module(source)
            wrapper = MetadataWrapper(module, unsafe_skip_copy=True)
            positions = wrapper.resolve(PositionProvider)
            imports = _ImportCollector()
            module.visit(imports)
            walker = _Walker(module, positions, imports.aliases)
            walker.walk(module)
            sites = _classify_sites(walker.raw_calls, walker.functions, imports.aliases)
            calls += sum(1 for site in sites if site.rule is not None)
        except Exception:
            parse_errors += 1
    return {
        "files_scanned": len(files),
        "direct_calls": calls,
        "parse_errors": parse_errors,
        "relative_to_repo": str(resolved_root),
    }
