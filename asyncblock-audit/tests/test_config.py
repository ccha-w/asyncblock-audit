from __future__ import annotations

from pathlib import Path

import pytest

from asyncblock.config import ConfigError, ToolConfig, load_config
from asyncblock.rules import RULES, expand_selectors, rule_by_selector


def test_defaults_when_no_pyproject_exists(tmp_path: Path) -> None:
    config = load_config(start=tmp_path)
    assert config == ToolConfig()
    assert config.select == frozenset(RULES)
    assert config.fail_on == "high"


def test_loads_section_from_pyproject_and_expands_selectors(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "demo"

[tool.asyncblock]
select = ["ASB001", "sync-http"]
ignore = ["ASB004"]
include_tests = true
exclude = ["docs/**", "*.generated.py"]
min_severity = "medium"
fail_on = "low"
""".strip()
        + "\n",
        encoding="utf-8",
    )
    config = load_config(start=tmp_path)
    assert config.select == frozenset({"ASB001", "ASB002"})
    assert config.ignore == frozenset({"ASB004"})
    assert config.include_tests is True
    assert config.exclude == ("docs/**", "*.generated.py")
    assert config.min_severity == "medium"
    assert config.fail_on == "low"


def test_loads_section_from_parent_and_explicit_path(tmp_path: Path) -> None:
    root = tmp_path / "project"
    nested = root / "src" / "package"
    nested.mkdir(parents=True)
    config_file = root / "pyproject.toml"
    config_file.write_text(
        '[tool.asyncblock]\nselect = "ASB001, sleep"\nfail_on = "never"\n',
        encoding="utf-8",
    )
    from_parent = load_config(start=nested)
    assert from_parent.select == frozenset({"ASB001"})
    assert from_parent.fail_on == "never"
    explicit = load_config(config_file, start=tmp_path)
    assert explicit == from_parent


def test_nearest_pyproject_without_section_stops_parent_search(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.asyncblock]\nfail_on = "low"\n',
        encoding="utf-8",
    )
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "pyproject.toml").write_text('[project]\nname = "child"\n', encoding="utf-8")
    assert load_config(start=nested) == ToolConfig()


@pytest.mark.parametrize(
    ("toml", "message"),
    [
        ("[tool.asyncblock]\nunknown = 1\n", "unknown tool.asyncblock option"),
        ("[tool.asyncblock]\nselect = 1\n", "must be a list of strings"),
        ("[tool.asyncblock]\nselect = ['NOT_A_RULE']\n", "unknown rule or category"),
        ("[tool.asyncblock]\ninclude_tests = 'yes'\n", "include_tests must be a boolean"),
        ("[tool.asyncblock]\nmin_severity = 'critical'\n", "min_severity must be"),
        ("[tool.asyncblock]\nfail_on = 'always'\n", "fail_on must be"),
        ("[tool.asyncblock\n", "cannot read"),
        ("tool = 1\n", "must be a TOML table"),
    ],
)
def test_invalid_config_reports_clear_error(tmp_path: Path, toml: str, message: str) -> None:
    path = tmp_path / "pyproject.toml"
    path.write_text(toml, encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_config(start=tmp_path)


def test_explicit_config_errors(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="does not exist"):
        load_config(tmp_path / "missing.toml")
    no_section = tmp_path / "empty.toml"
    no_section.write_text("[project]\nname='x'\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="has no"):
        load_config(no_section)
    not_table = tmp_path / "bad.toml"
    not_table.write_text('tool = "x"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="must be a TOML table"):
        load_config(not_table)


def test_rule_selectors_support_ids_slugs_categories_and_errors() -> None:
    assert [rule.id for rule in rule_by_selector("ASB002")] == ["ASB002"]
    assert [rule.id for rule in rule_by_selector("sync-http")] == ["ASB002"]
    assert [rule.id for rule in rule_by_selector("blocking-sleep")] == ["ASB001"]
    assert expand_selectors(["sync-helper", "ASB001", "ASB001"]) == frozenset({"ASB005", "ASB001"})
    with pytest.raises(ValueError, match="unknown rule or category"):
        rule_by_selector("ASB999")
