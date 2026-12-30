from __future__ import annotations

import json
from pathlib import Path

from asyncblock.cli import main


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _run(monkeypatch, capsys, cwd: Path, args: list[str]):
    monkeypatch.chdir(cwd)
    exit_code = main(args)
    captured = capsys.readouterr()
    return exit_code, captured.out, captured.err


def _sleep_project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    _write(
        project / "app.py",
        "import time\nasync def f():\n    time.sleep(1)\n",
    )
    return project


def test_scan_table_and_failure_thresholds(monkeypatch, capsys, tmp_path: Path) -> None:
    project = _sleep_project(tmp_path)
    code, out, err = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--fail-on", "high"],
    )
    assert code == 0
    assert err == ""
    assert "AsyncBlock — 1 finding(s) in 1 file(s)" in out
    assert "medium 1" in out
    assert "ASB001" in out and "app.py:3:5" in out

    code, out, _ = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--fail-on", "medium"],
    )
    assert code == 1
    code, out, _ = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--fail-on", "never"],
    )
    assert code == 0
    code, out, _ = _run(monkeypatch, capsys, project, ["scan", "--fail-on", "never"])
    assert code == 0
    assert "1 finding(s) in 1 file(s)" in out


def test_scan_json_to_file_and_sarif_html_to_stdout(monkeypatch, capsys, tmp_path: Path) -> None:
    project = _sleep_project(tmp_path)
    output = tmp_path / "reports" / "audit.json"
    code, out, err = _run(
        monkeypatch,
        capsys,
        tmp_path,
        [
            "scan",
            str(project),
            "--format",
            "json",
            "--output",
            str(output),
            "--fail-on",
            "medium",
        ],
    )
    assert code == 1
    assert err == ""
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["summary"]["findings"] == 1
    assert data["findings"][0]["rule_id"] == "ASB001"

    code, out, _ = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--format", "sarif", "--fail-on", "never"],
    )
    assert code == 0
    sarif = json.loads(out)
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["results"][0]["ruleId"] == "ASB001"

    html_output = tmp_path / "reports" / "audit.html"
    code, out, _ = _run(
        monkeypatch,
        capsys,
        tmp_path,
        [
            "scan",
            str(project),
            "--format",
            "html",
            "--output",
            str(html_output),
            "--fail-on",
            "never",
        ],
    )
    assert code == 0
    assert out == ""
    text = html_output.read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>")
    assert "AsyncBlock 审计报告" in text
    assert "ASB001" in text
    assert "app.py:3:5" in text


def test_scan_table_to_file_prints_confirmation(monkeypatch, capsys, tmp_path: Path) -> None:
    project = _sleep_project(tmp_path)
    output = tmp_path / "out" / "table.txt"
    code, out, _ = _run(
        monkeypatch,
        capsys,
        tmp_path,
        [
            "scan",
            str(project),
            "--output",
            str(output),
            "--fail-on",
            "never",
        ],
    )
    assert code == 0
    assert "Wrote" in out
    assert "AsyncBlock — 1 finding" in output.read_text(encoding="utf-8")


def test_pyproject_config_and_cli_overrides(monkeypatch, capsys, tmp_path: Path) -> None:
    project = tmp_path
    _write(
        project / "app.py",
        "import requests\nasync def f():\n    requests.get('https://example.test')\n",
    )
    _write(
        project / "tests" / "test_app.py",
        "import time\nasync def test_f():\n    time.sleep(1)\n",
    )
    _write(
        project / "pyproject.toml",
        (
            "[tool.asyncblock]\n"
            "select = ['ASB001', 'ASB002']\n"
            "ignore = ['ASB002']\n"
            "include_tests = true\n"
            "fail_on = 'medium'\n"
        ),
    )
    code, out, err = _run(monkeypatch, capsys, project, ["scan", ".", "--fail-on", "never"])
    assert code == 0
    assert err == ""
    assert "1 finding(s) in 2 file(s)" in out
    assert "ASB001" in out and "requests.get" not in out

    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        ["scan", ".", "--select", "ASB002", "--ignore", "ASB001", "--fail-on", "high"],
    )
    # CLI --select and --ignore replace the corresponding config lists.
    assert code == 1
    assert "1 finding(s) in 2 file(s)" in out
    assert "requests.get" in out

    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        [
            "scan",
            ".",
            "--select",
            "ASB002",
            "--ignore",
            "ASB001",
            "--fail-on",
            "high",
            "--exclude-tests",
        ],
    )
    # CLI --ignore replaces the config ignore list, so only ASB001 remains ignored
    # and the HTTP finding becomes visible.
    assert code == 1
    assert "1 finding(s) in 1 file(s)" in out
    assert "requests.get" in out

    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        ["scan", ".", "--exclude-tests", "--fail-on", "medium"],
    )
    assert code == 0
    assert "0 finding(s) in 1 file(s)" in out
    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        ["scan", ".", "--include-tests", "--fail-on", "medium"],
    )
    assert code == 1
    assert "1 finding(s) in 2 file(s)" in out


def test_explicit_config_and_configuration_error_exit_codes(
    monkeypatch, capsys, tmp_path: Path
) -> None:
    project = _sleep_project(tmp_path)
    config = tmp_path / "custom.toml"
    config.write_text('[tool.asyncblock]\nfail_on = "medium"\n', encoding="utf-8")
    code, _, _ = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--config", str(config)],
    )
    assert code == 1

    code, _, err = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--config", str(tmp_path / "missing.toml")],
    )
    assert code == 2
    assert "does not exist" in err

    (tmp_path / "pyproject.toml").write_text(
        "[tool.asyncblock]\nnot_a_key = true\n", encoding="utf-8"
    )
    code, _, err = _run(monkeypatch, capsys, tmp_path, ["scan", str(project)])
    assert code == 2
    assert "unknown tool.asyncblock option" in err


def test_scan_usage_errors_do_not_raise(monkeypatch, capsys, tmp_path: Path) -> None:
    project = _sleep_project(tmp_path)
    code, _, err = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--select", "NOT_A_RULE"],
    )
    assert code == 2
    assert "unknown rule or category" in err
    code, _, err = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(tmp_path / "nope.py")],
    )
    assert code == 2
    assert "does not exist" in err
    code, _, err = _run(
        monkeypatch,
        capsys,
        tmp_path,
        ["scan", str(project), "--min-severity", "high", "--ignore", ""],
    )
    assert code == 2
    assert "--ignore requires" in err


def test_fix_preview_check_and_write_lifecycle(monkeypatch, capsys, tmp_path: Path) -> None:
    project = _sleep_project(tmp_path)
    app = project / "app.py"
    original = app.read_text(encoding="utf-8")

    code, out, _ = _run(monkeypatch, capsys, project, ["fix", "--check"])
    assert code == 1
    assert "--- a/app.py" in out
    assert "would be rewritten" in out
    assert app.read_text(encoding="utf-8") == original

    code, out, _ = _run(monkeypatch, capsys, project, ["fix"])
    assert code == 0
    assert "--- a/app.py" in out
    assert app.read_text(encoding="utf-8") == original

    code, out, err = _run(monkeypatch, capsys, project, ["fix", "--write"])
    assert code == 0
    assert err == ""
    assert "Fixed app.py: 1 finding(s)." in out
    assert "Wrote 1 file(s)." in out
    fixed = app.read_text(encoding="utf-8")
    assert "import asyncio as _asyncblock_asyncio" in fixed
    assert "await _asyncblock_asyncio.to_thread(time.sleep, 1)" in fixed

    code, out, _ = _run(monkeypatch, capsys, project, ["fix", "--check"])
    assert code == 0
    assert "No auto-fixable findings." in out
    code, out, _ = _run(monkeypatch, capsys, project, ["scan", ".", "--fail-on", "low"])
    assert code == 0
    assert "0 finding(s)" in out


def test_fix_respects_test_filter_and_include_tests(monkeypatch, capsys, tmp_path: Path) -> None:
    project = tmp_path
    _write(project / "app.py", "import time\nasync def f():\n    time.sleep(1)\n")
    _write(project / "tests" / "test_x.py", "import time\nasync def test_x():\n    time.sleep(1)\n")
    code, out, _ = _run(monkeypatch, capsys, project, ["fix", ".", "--write"])
    assert code == 0
    assert "time.sleep(1)" in (project / "tests" / "test_x.py").read_text(encoding="utf-8")
    assert "to_thread" not in (project / "tests" / "test_x.py").read_text(encoding="utf-8")
    assert "to_thread" in (project / "app.py").read_text(encoding="utf-8")
    code, out, _ = _run(monkeypatch, capsys, project, ["fix", ".", "--include-tests", "--write"])
    assert code == 0
    assert "to_thread" in (project / "tests" / "test_x.py").read_text(encoding="utf-8")


def test_fix_handles_no_changes_and_syntax_error_file(monkeypatch, capsys, tmp_path: Path) -> None:
    project = tmp_path / "project"
    _write(project / "only_awaited.py", "import time\nasync def f():\n    await time.sleep(1)\n")
    _write(project / "broken.py", "async def broken(:\n    pass\n")
    code, out, err = _run(monkeypatch, capsys, project, ["fix", "."])
    assert code == 2
    assert "No auto-fixable findings." in out
    assert "broken.py" in err


def test_rules_table_json_and_unknown_rule(monkeypatch, capsys, tmp_path: Path) -> None:
    code, out, err = _run(monkeypatch, capsys, tmp_path, ["rules", "ASB004"])
    assert code == 0
    assert err == ""
    assert "ASB004" in out
    assert "blocking-file-io" in out
    assert "fixable: False" in out
    assert "builtins.open" in out

    code, out, _ = _run(monkeypatch, capsys, tmp_path, ["rules", "--format", "json"])
    assert code == 0
    data = json.loads(out)
    assert [item["id"] for item in data["rules"]] == [
        "ASB001",
        "ASB002",
        "ASB003",
        "ASB004",
        "ASB005",
    ]
    assert all({"guidance", "targets", "severity"} <= set(item) for item in data["rules"])

    code, _, err = _run(monkeypatch, capsys, tmp_path, ["rules", "ASB999"])
    assert code == 2
    assert "unknown rule or category" in err


def test_scan_filters_and_output_formatting(monkeypatch, capsys, tmp_path: Path) -> None:
    project = tmp_path
    _write(project / "app.py", "import time\nasync def f():\n    time.sleep(1)\n")
    _write(project / "ignored.py", "import time\nasync def g():\n    time.sleep(1)\n")
    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        ["scan", ".", "--exclude", "ignored.py", "--fail-on", "never"],
    )
    assert code == 0
    assert "1 finding(s) in 1 file(s)" in out
    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        ["scan", ".", "--min-severity", "high", "--fail-on", "low"],
    )
    assert code == 0
    assert "0 finding(s)" in out
    code, out, _ = _run(
        monkeypatch,
        capsys,
        project,
        ["scan", ".", "--ignore", "blocking-sleep", "--fail-on", "low"],
    )
    assert code == 0
    assert "0 finding(s)" in out
