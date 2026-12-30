from __future__ import annotations

from pathlib import Path

import pytest

from asyncblock import analyze_source
from asyncblock.analyzer import ScanOptions, scan_paths
from asyncblock.discovery import DiscoveryError


def rules_of(source: str, path: str = "sample.py") -> list[str]:
    return [finding.rule_id for finding in analyze_source(source, path=path)]


def test_direct_import_alias_and_from_alias_targets_are_resolved() -> None:
    source = (
        "import requests as http\n"
        "from time import sleep as nap\n"
        "import urllib.request as urlreq\n"
        "from requests import post as send\n"
        "\n"
        "async def download(url):\n"
        "    http.get(url)\n"
        "    nap(1)\n"
        "    urlreq.urlopen(url)\n"
        "    send(url)\n"
    )
    findings = analyze_source(source, path="aliases.py")
    assert [(item.rule_id, item.target, item.line) for item in findings] == [
        ("ASB002", "requests.get", 7),
        ("ASB001", "time.sleep", 8),
        ("ASB002", "urllib.request.urlopen", 9),
        ("ASB002", "requests.post", 10),
    ]
    assert all(item.direct and item.fixable for item in findings)
    assert all(item.evidence[0].role == "sink" for item in findings)


def test_import_module_without_alias_binds_root_and_nested_attribute() -> None:
    source = (
        "import urllib.request\n"
        "import httpx\n"
        "async def f(url):\n"
        "    urllib.request.urlretrieve(url, 'x')\n"
        "    httpx.stream('GET', url)\n"
    )
    findings = analyze_source(source)
    assert [item.target for item in findings] == [
        "urllib.request.urlretrieve",
        "httpx.stream",
    ]
    assert {item.category for item in findings} == {"sync-http"}


def test_sync_function_is_not_reported_but_async_nested_function_is() -> None:
    source = (
        "import time\n"
        "import requests\n"
        "def synchronous():\n"
        "    time.sleep(1)\n"
        "async def outer():\n"
        "    def inner():\n"
        "        time.sleep(2)\n"
        "        async def deep():\n"
        "            requests.get('https://example.test')\n"
        "    return inner\n"
    )
    findings = analyze_source(source)
    assert len(findings) == 1
    assert findings[0].rule_id == "ASB002"
    assert findings[0].function == "outer.inner.deep"


def test_class_body_is_reported_but_not_marked_fixable_and_methods_work() -> None:
    source = (
        "import time\n"
        "import requests\n"
        "async def outer():\n"
        "    class Local:\n"
        "        value = time.sleep(3)\n"
        "        async def method(self):\n"
        "            requests.post('https://example.test')\n"
        "    return Local\n"
    )
    findings = analyze_source(source)
    class_body = next(item for item in findings if item.line == 5)
    method = next(item for item in findings if item.line == 7)
    assert class_body.rule_id == "ASB001"
    assert class_body.function == "outer"
    assert class_body.fixable is False
    assert method.rule_id == "ASB002"
    assert method.function == "outer.Local.method"
    assert method.fixable is True


def test_function_defaults_are_evaluated_in_the_enclosing_async_context() -> None:
    source = (
        "import time\n"
        "async def outer():\n"
        "    def with_default(wait=time.sleep(4)):\n"
        "        return wait\n"
        "    return with_default\n"
    )
    findings = analyze_source(source)
    assert len(findings) == 1
    assert findings[0].rule_id == "ASB001"
    assert findings[0].line == 3
    assert findings[0].function == "outer"


def test_lambda_body_is_deferred_and_does_not_inherit_async_context() -> None:
    source = (
        "import asyncio\n"
        "import time\n"
        "import requests\n"
        "async def f(url):\n"
        "    later = lambda: time.sleep(1)\n"
        "    return later\n"
        "async def g(url):\n"
        "    await asyncio.to_thread(lambda: requests.get(url))\n"
    )
    assert analyze_source(source) == []


def test_to_thread_function_references_are_not_mistaken_for_calls() -> None:
    source = (
        "import asyncio\n"
        "import time\n"
        "import requests\n"
        "def blocked():\n"
        "    time.sleep(1)\n"
        "    return requests.get('https://example.test')\n"
        "async def f():\n"
        "    await asyncio.to_thread(time.sleep, 1)\n"
        "    await asyncio.to_thread(blocked)\n"
    )
    assert analyze_source(source) == []


def test_direct_helper_chain_produces_one_finding_with_full_evidence() -> None:
    source = (
        "import requests\n"
        "def load():\n"
        "    return requests.get('https://example.test')\n"
        "def fetch():\n"
        "    return load()\n"
        "async def endpoint():\n"
        "    return fetch()\n"
    )
    findings = analyze_source(source, path="chain.py")
    assert len(findings) == 1
    finding = findings[0]
    assert finding.rule_id == "ASB005"
    assert finding.root_rule_id == "ASB002"
    assert finding.direct is False
    assert finding.fixable is True
    assert finding.function == "endpoint"
    assert finding.target == "fetch"
    assert finding.severity == "high"
    assert finding.confidence == "medium"
    assert [item.role for item in finding.evidence] == ["helper-call", "helper-call", "sink"]
    assert [item.target for item in finding.evidence] == ["fetch", "load", "requests.get"]
    assert [item.line for item in finding.evidence] == [7, 5, 3]
    assert "fetch -> load -> requests.get" in finding.message
    assert finding.fingerprint


def test_helper_cycle_terminates_without_findings() -> None:
    source = "def a():\n    return b()\ndef b():\n    return a()\nasync def f():\n    return a()\n"
    assert analyze_source(source) == []


def test_helper_prefers_highest_severity_path() -> None:
    source = (
        "import requests\n"
        "def helper():\n"
        "    open('x')\n"
        "    requests.get('https://example.test')\n"
        "async def f():\n"
        "    helper()\n"
    )
    findings = analyze_source(source)
    assert len(findings) == 1
    assert findings[0].rule_id == "ASB005"
    assert findings[0].root_rule_id == "ASB002"
    assert findings[0].severity == "high"
    assert findings[0].evidence[-1].target == "requests.get"


def test_helper_with_only_file_open_inherits_low_severity() -> None:
    source = "def helper():\n    return open('x').read()\nasync def f():\n    return helper()\n"
    finding = analyze_source(source)[0]
    assert finding.rule_id == "ASB005"
    assert finding.root_rule_id == "ASB004"
    assert finding.severity == "low"
    assert finding.evidence[-1].target == "builtins.open"


def test_async_helper_is_not_reported_as_sync_helper() -> None:
    source = (
        "import time\nasync def slow():\n    time.sleep(1)\nasync def caller():\n    await slow()\n"
    )
    findings = analyze_source(source)
    assert [(item.rule_id, item.function) for item in findings] == [("ASB001", "slow")]


def test_self_and_cls_method_helpers_are_resolved_inside_class() -> None:
    source = (
        "import time\n"
        "class Client:\n"
        "    def _wait(self):\n"
        "        return time.sleep(1)\n"
        "    async def fetch(self):\n"
        "        return self._wait()\n"
        "    @classmethod\n"
        "    def _cls_wait(cls):\n"
        "        return time.sleep(2)\n"
        "    @classmethod\n"
        "    async def from_cls(cls):\n"
        "        return cls._cls_wait()\n"
    )
    findings = analyze_source(source)
    assert [(item.rule_id, item.function, item.target) for item in findings] == [
        ("ASB005", "Client.fetch", "Client._wait"),
        ("ASB005", "Client.from_cls", "Client._cls_wait"),
    ]
    assert findings[0].evidence[-1].target == "time.sleep"


def test_bare_method_name_is_not_treated_as_class_method_lookup() -> None:
    source = (
        "import time\n"
        "class C:\n"
        "    def helper(self):\n"
        "        time.sleep(1)\n"
        "    async def method(self):\n"
        "        return helper()\n"
    )
    assert analyze_source(source) == []


def test_awaited_blocking_call_is_reported_but_not_marked_fixable() -> None:
    source = "import time\nasync def f():\n    return await time.sleep(1)\n"
    finding = analyze_source(source)[0]
    assert finding.rule_id == "ASB001"
    assert finding.fixable is False


def test_call_inside_fstring_is_not_marked_fixable() -> None:
    source = "import requests\nasync def f(url):\n    return f'{requests.get(url)}'\n"
    finding = analyze_source(source)[0]
    assert finding.rule_id == "ASB002"
    assert finding.fixable is False


def test_noqa_comment_suppresses_one_rule_or_all_rules() -> None:
    source = (
        "import time\n"
        "import requests\n"
        "async def f(url):\n"
        "    time.sleep(1)  # noqa: ASB001\n"
        "    requests.get(url)  # noqa\n"
        "    requests.post(url)  # noqa: ASB001\n"
    )
    findings = analyze_source(source)
    assert [(item.rule_id, item.line) for item in findings] == [("ASB002", 6)]


def test_noqa_must_be_a_real_comment_not_a_string_literal() -> None:
    source = "import time\nasync def f():\n    message = '# noqa: ASB001'; time.sleep(1)\n"
    assert [item.rule_id for item in analyze_source(source)] == ["ASB001"]


def test_noqa_on_helper_call_accepts_reported_or_root_rule() -> None:
    source = (
        "import time\n"
        "def helper():\n"
        "    time.sleep(1)\n"
        "async def a():\n"
        "    helper()  # noqa: ASB005\n"
        "async def b():\n"
        "    helper()  # noqa: ASB001\n"
        "async def c():\n"
        "    helper()\n"
    )
    findings = analyze_source(source)
    assert [(item.rule_id, item.function) for item in findings] == [("ASB005", "c")]


def test_noqa_on_blocking_sink_suppresses_propagated_helper_finding() -> None:
    source = (
        "import time\n"
        "def helper():\n"
        "    time.sleep(1)  # noqa: ASB001\n"
        "async def f():\n"
        "    helper()\n"
    )
    assert analyze_source(source) == []


def test_open_is_builtin_but_a_local_function_can_shadow_it() -> None:
    builtin_source = "import io\nasync def builtin_calls():\n    open('a')\n    io.open('b')\n"
    builtin_findings = analyze_source(builtin_source)
    assert [(item.rule_id, item.function, item.root_rule_id) for item in builtin_findings] == [
        ("ASB004", "builtin_calls", "ASB004"),
        ("ASB004", "builtin_calls", "ASB004"),
    ]
    assert all(item.fixable is False for item in builtin_findings)

    shadowed_source = (
        "def open(path):\n"
        "    import time\n"
        "    time.sleep(1)\n"
        "async def shadowed():\n"
        "    open('c')\n"
    )
    shadowed = analyze_source(shadowed_source)
    assert [(item.rule_id, item.function, item.root_rule_id) for item in shadowed] == [
        ("ASB005", "shadowed", "ASB001")
    ]
    assert shadowed[0].fixable is True


def test_relative_and_star_imports_do_not_create_false_absolute_targets() -> None:
    source = (
        "from .requests import get as g\n"
        "from time import *\n"
        "async def f():\n"
        "    g('x')\n"
        "    sleep(1)\n"
    )
    assert analyze_source(source) == []


def test_arbitrary_object_attributes_are_not_guessed_as_self_methods() -> None:
    source = (
        "import time\n"
        "class C:\n"
        "    def helper(self):\n"
        "        time.sleep(1)\n"
        "async def f(obj):\n"
        "    return obj.helper()\n"
    )
    assert analyze_source(source) == []


def test_is_test_flag_and_deterministic_fingerprints() -> None:
    source = "import time\nasync def f():\n    time.sleep(1)\n    time.sleep(1)\n"
    first = analyze_source(source, path="tests/test_x.py", is_test=True)
    second = analyze_source("import time\n\n\n" + source, path="tests/test_x.py", is_test=True)
    assert len(first) == 2
    assert len({item.fingerprint for item in first}) == 2
    assert {item.fingerprint for item in first} == {item.fingerprint for item in second}
    assert all(item.is_test for item in first)
    assert [item.line for item in second] == [6, 7]


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_scan_paths_discovers_excludes_tests_and_skips_noise(tmp_path: Path) -> None:
    _write(
        tmp_path / "src" / "app.py",
        "import time\nasync def f():\n    time.sleep(1)\n",
    )
    _write(
        tmp_path / "tests" / "test_app.py",
        "import time\nasync def test_f():\n    time.sleep(1)\n",
    )
    _write(
        tmp_path / "src" / "generated" / "auto.py",
        "import time\nasync def auto():\n    time.sleep(1)\n",
    )
    _write(
        tmp_path / ".venv" / "lib" / "skip.py",
        "import time\nasync def skip():\n    time.sleep(1)\n",
    )
    report = scan_paths([tmp_path], ScanOptions(excludes=("src/generated/**",)))
    assert report.files == ["src/app.py"]
    assert report.files_scanned == 1
    assert report.files_skipped == 2
    assert [item.path for item in report.findings] == ["src/app.py"]
    assert report.findings[0].is_test is False

    with_tests = scan_paths(
        [tmp_path],
        ScanOptions(include_tests=True, excludes=("src/generated/**",)),
    )
    assert with_tests.files == ["src/app.py", "tests/test_app.py"]
    assert {item.path: item.is_test for item in with_tests.findings} == {
        "src/app.py": False,
        "tests/test_app.py": True,
    }


def test_scan_paths_records_parse_errors_and_continues(tmp_path: Path) -> None:
    _write(tmp_path / "bad.py", "async def broken(:\n    pass\n")
    _write(tmp_path / "good.py", "import time\nasync def f():\n    time.sleep(1)\n")
    report = scan_paths([tmp_path])
    assert report.files == ["bad.py", "good.py"]
    assert report.files_scanned == 2
    assert [error.path for error in report.parse_errors] == ["bad.py"]
    assert [item.path for item in report.findings] == ["good.py"]


def test_scan_paths_selection_ignore_and_severity_filters() -> None:
    with_helpers = (
        "import time\n"
        "def helper():\n"
        "    time.sleep(1)\n"
        "async def f():\n"
        "    time.sleep(1)\n"
        "    helper()\n"
    )
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as directory:
        root = Path(directory)
        _write(root / "app.py", with_helpers)
        all_items = scan_paths([root])
        assert [(item.rule_id, item.direct) for item in all_items.findings] == [
            ("ASB001", True),
            ("ASB005", False),
        ]
        selected_sleep = scan_paths([root], ScanOptions(select=frozenset({"ASB001"})))
        assert [item.rule_id for item in selected_sleep.findings] == ["ASB001", "ASB005"]
        selected_helper = scan_paths([root], ScanOptions(select=frozenset({"ASB005"})))
        assert [item.rule_id for item in selected_helper.findings] == ["ASB005"]
        ignored = scan_paths([root], ScanOptions(ignore=frozenset({"ASB001"})))
        assert ignored.findings == []
        high_only = scan_paths([root], ScanOptions(min_severity="high"))
        assert high_only.findings == []


def test_scan_paths_reports_missing_inputs() -> None:
    with pytest.raises(DiscoveryError, match="does not exist"):
        scan_paths(["this-path-should-not-exist"])
