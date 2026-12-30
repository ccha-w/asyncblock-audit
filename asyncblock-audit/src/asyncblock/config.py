"""Read ``[tool.asyncblock]`` from pyproject.toml without a TOML dependency."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised only on Python 3.10
    import tomli as tomllib  # type: ignore[no-redef]

from .rules import RULES, expand_selectors

ALLOWED_KEYS = {"select", "ignore", "include_tests", "exclude", "min_severity", "fail_on"}
SEVERITIES = ("low", "medium", "high")
FAIL_ON_VALUES = ("low", "medium", "high", "never")


class ConfigError(ValueError):
    """Invalid or unreadable AsyncBlock configuration."""


@dataclass(frozen=True, slots=True)
class ToolConfig:
    select: frozenset[str] = field(default_factory=lambda: frozenset(RULES))
    ignore: frozenset[str] = field(default_factory=frozenset)
    include_tests: bool = False
    exclude: tuple[str, ...] = ()
    min_severity: str = "low"
    fail_on: str = "high"


def _as_string_list(value: Any, key: str) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return [item.strip() for item in value if item.strip()]
    raise ConfigError(f"tool.asyncblock.{key} must be a list of strings")


def _parse_section(section: Any) -> ToolConfig:
    if not isinstance(section, dict):
        raise ConfigError("tool.asyncblock must be a TOML table")
    unknown = set(section) - ALLOWED_KEYS
    if unknown:
        raise ConfigError(f"unknown tool.asyncblock option(s): {', '.join(sorted(unknown))}")
    selectors = _as_string_list(section.get("select", list(RULES)), "select")
    ignore_list = _as_string_list(section.get("ignore", []), "ignore")
    exclude = tuple(_as_string_list(section.get("exclude", []), "exclude"))
    try:
        select = expand_selectors(selectors)
        ignore = expand_selectors(ignore_list) if ignore_list else frozenset()
    except ValueError as error:
        raise ConfigError(str(error)) from error
    include_tests = section.get("include_tests", False)
    if not isinstance(include_tests, bool):
        raise ConfigError("tool.asyncblock.include_tests must be a boolean")
    min_severity = section.get("min_severity", "low")
    if min_severity not in SEVERITIES:
        raise ConfigError("tool.asyncblock.min_severity must be low, medium or high")
    fail_on = section.get("fail_on", "high")
    if fail_on not in FAIL_ON_VALUES:
        raise ConfigError("tool.asyncblock.fail_on must be low, medium, high or never")
    return ToolConfig(
        select=select,
        ignore=ignore,
        include_tests=include_tests,
        exclude=exclude,
        min_severity=min_severity,
        fail_on=fail_on,
    )


def load_config(explicit: str | Path | None = None, *, start: Path | None = None) -> ToolConfig:
    """Load explicit config or search cwd/parents for a pyproject with this table."""

    if explicit is not None:
        path = Path(explicit).resolve()
        if not path.is_file():
            raise ConfigError(f"config file does not exist: {explicit}")
        try:
            with path.open("rb") as stream:
                data = tomllib.load(stream)
        except (OSError, tomllib.TOMLDecodeError) as error:
            raise ConfigError(f"cannot read {path}: {error}") from error
        tool_table = data.get("tool", {})
        if not isinstance(tool_table, dict):
            raise ConfigError("tool must be a TOML table")
        section = tool_table.get("asyncblock")
        if section is None:
            raise ConfigError(f"{path} has no [tool.asyncblock] table")
        return _parse_section(section)

    directory = (start or Path.cwd()).resolve()
    for parent in (directory, *directory.parents):
        candidate = parent / "pyproject.toml"
        if not candidate.is_file():
            continue
        try:
            with candidate.open("rb") as stream:
                data = tomllib.load(stream)
        except (OSError, tomllib.TOMLDecodeError) as error:
            raise ConfigError(f"cannot read {candidate}: {error}") from error
        tool_table = data.get("tool", {})
        if not isinstance(tool_table, dict):
            raise ConfigError(f"{candidate}: tool must be a TOML table")
        section = tool_table.get("asyncblock")
        if section is not None:
            return _parse_section(section)
        # Stop at the nearest project file. A nested package should not inherit
        # settings from an unrelated parent project.
        return ToolConfig()
    return ToolConfig()
