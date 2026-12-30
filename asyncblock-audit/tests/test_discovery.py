from __future__ import annotations

from pathlib import Path

import pytest

from asyncblock.discovery import DiscoveryError, discover_files, is_test_path


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_app.py", True),
        ("pkg/tests/helpers.py", True),
        ("test.py", True),
        ("conftest.py", True),
        ("pkg/app_test.py", True),
        ("src/testing_utils.py", False),
        ("src/app.py", False),
        ("docs/tests.md", False),
    ],
)
def test_test_path_classification(path: str, expected: bool) -> None:
    assert is_test_path(path) is expected


def _touch(root: Path, relative: str, text: str = "pass\n") -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_discovery_is_sorted_and_skips_test_and_excluded_files(tmp_path: Path) -> None:
    _touch(tmp_path, "z.py")
    _touch(tmp_path, "a.py")
    _touch(tmp_path, Path("pkg") / "b.py")
    _touch(tmp_path, Path("tests") / "test_a.py")
    _touch(tmp_path, Path("pkg") / "generated" / "x.py")
    _touch(tmp_path, Path("pkg") / "x.generated.py")
    _touch(tmp_path, "notes.txt")
    _touch(tmp_path, Path(".venv") / "lib" / "x.py")
    root, files, skipped = discover_files(
        [tmp_path],
        excludes=("pkg/generated/**", "*.generated.py"),
    )
    assert root == tmp_path.resolve()
    assert [path.relative_to(root).as_posix() for path in files] == [
        "a.py",
        "pkg/b.py",
        "z.py",
    ]
    assert skipped == 3


def test_discovery_include_tests_flag(tmp_path: Path) -> None:
    _touch(tmp_path, "app.py")
    _touch(tmp_path, Path("tests") / "test_app.py")
    root, files, skipped = discover_files([tmp_path], include_tests=True)
    assert [path.relative_to(root).as_posix() for path in files] == [
        "app.py",
        "tests/test_app.py",
    ]
    assert skipped == 0


def test_explicit_test_file_is_still_filtered_by_default(tmp_path: Path) -> None:
    test_file = _touch(tmp_path, "test_only.py")
    root, files, skipped = discover_files([test_file])
    assert root == tmp_path.resolve()
    assert files == []
    assert skipped == 1
    _, included, _ = discover_files([test_file], include_tests=True)
    assert included == [test_file.resolve()]


def test_explicit_non_python_file_is_ignored(tmp_path: Path) -> None:
    other = _touch(tmp_path, "README.md", "not python\n")
    _, files, skipped = discover_files([other])
    assert files == []
    assert skipped == 0


def test_multiple_inputs_use_common_parent_as_root(tmp_path: Path) -> None:
    first = _touch(tmp_path / "src", "one.py")
    second = _touch(tmp_path / "tests", "two.py")
    root, files, skipped = discover_files([first, second])
    assert root == tmp_path.resolve()
    assert [path.relative_to(root).as_posix() for path in files] == ["src/one.py"]
    assert skipped == 1


def test_missing_input_raises_discovery_error(tmp_path: Path) -> None:
    with pytest.raises(DiscoveryError, match="does not exist"):
        discover_files([tmp_path / "missing"])
