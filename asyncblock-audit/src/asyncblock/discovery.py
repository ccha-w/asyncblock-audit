"""Deterministic Python-file discovery and test-file classification."""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterable, Sequence
from pathlib import Path

EXCLUDED_DIRS = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "env",
        ".env",
        ".tox",
        ".nox",
        ".eggs",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".hypothesis",
        "__pycache__",
        "node_modules",
        "site-packages",
        "build",
        "dist",
    }
)

_TEST_DIRS = frozenset({"test", "tests", "testing"})


class DiscoveryError(ValueError):
    """Raised when a requested input path does not exist."""


def is_test_path(relative_path: str) -> bool:
    path = Path(relative_path)
    parts = {part.lower() for part in path.parts[:-1]}
    if parts & _TEST_DIRS:
        return True
    name = path.name.lower()
    return (
        name.startswith("test_") or name.endswith("_test.py") or name in {"test.py", "conftest.py"}
    )


def _is_excluded(relative_path: str, excludes: Iterable[str]) -> bool:
    for raw in excludes:
        pattern = raw.replace("\\", "/").strip()
        if not pattern:
            continue
        if fnmatch.fnmatch(relative_path, pattern):
            return True
        if "/" not in pattern and fnmatch.fnmatch(Path(relative_path).name, pattern):
            return True
    return False


def discover_files(
    paths: Sequence[str | os.PathLike[str]] | None,
    *,
    include_tests: bool = False,
    excludes: Iterable[str] = (),
) -> tuple[Path, list[Path], int]:
    """Return ``(root, selected_files, skipped_python_files)``.

    Paths in the result are relative to ``root`` and sorted case-insensitively.
    The skipped counter includes Python files rejected by the test-file policy
    or by an exclude glob.
    """

    requested = [Path(item) for item in (paths or ["."])]
    resolved: list[Path] = []
    for path in requested:
        if not path.exists():
            raise DiscoveryError(f"path does not exist: {path}")
        resolved.append(path.resolve())

    bases = [path if path.is_dir() else path.parent for path in resolved]
    root = Path(os.path.commonpath([str(path) for path in bases]))
    excludes_tuple = tuple(excludes)

    candidates: set[Path] = set()
    for path in resolved:
        if path.is_file():
            if path.suffix == ".py":
                candidates.add(path)
            continue
        for current, dirs, filenames in os.walk(path, followlinks=False):
            dirs[:] = sorted(
                name
                for name in dirs
                if name not in EXCLUDED_DIRS and not (Path(current) / name).is_symlink()
            )
            for filename in sorted(filenames):
                if filename.endswith(".py"):
                    candidates.add(Path(current) / filename)

    selected: list[Path] = []
    skipped = 0
    for path in candidates:
        relative = path.relative_to(root).as_posix()
        if _is_excluded(relative, excludes_tuple):
            skipped += 1
            continue
        if not include_tests and is_test_path(relative):
            skipped += 1
            continue
        selected.append(path)

    selected.sort(key=lambda item: item.relative_to(root).as_posix().lower())
    return root, selected, skipped
