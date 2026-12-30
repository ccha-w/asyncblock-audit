from __future__ import annotations

from asyncblock.analyzer import ScanOptions, analyze_source
from asyncblock.fixer import _compiles, fix_source, unified_diff
from asyncblock.rules import RULES


def test_fix_direct_call_with_existing_asyncio_import() -> None:
    source = (
        "import asyncio as _asyncblock_asyncio\nimport time\nasync def f():\n    time.sleep(1)\n"
    )
    result = fix_source(source, "direct.py")
    assert result.changed is True
    assert result.error is None
    assert result.fixed.count("import asyncio as _asyncblock_asyncio") == 1
    assert "(await _asyncblock_asyncio.to_thread(time.sleep, 1))" in result.fixed
    assert _compiles(result.fixed, "direct.py")
    assert analyze_source(result.fixed) == []
    assert [item.rule_id for item in result.applied] == ["ASB001"]


def test_fix_adds_import_after_docstring_and_future_import() -> None:
    source = (
        '"""Module documentation."""\n'
        "from __future__ import annotations\n"
        "\n"
        "import requests\n"
        "\n"
        "async def get_it(url):\n"
        "    response = requests.get(url, timeout=3)\n"
        "    return response.json()\n"
    )
    result = fix_source(source, "doc.py")
    lines = result.fixed.splitlines()
    assert lines[0] == '"""Module documentation."""'
    assert lines[1] == "from __future__ import annotations"
    assert lines[2] == "import asyncio as _asyncblock_asyncio"
    assert lines.index("import requests") > 2
    assert "to_thread(requests.get, url, timeout=3)" in result.fixed
    assert _compiles(result.fixed, "doc.py")
    assert analyze_source(result.fixed) == []


def test_fix_helper_call_without_arguments_has_no_trailing_comma() -> None:
    source = (
        "import time\n"
        "def helper():\n"
        "    return time.sleep(1)\n"
        "async def f():\n"
        "    return helper()\n"
    )
    result = fix_source(source, "helper.py")
    assert "to_thread(helper))" in result.fixed
    assert "to_thread(helper, )" not in result.fixed
    assert result.fixed.count("(await _asyncblock_asyncio.to_thread(") == 1
    assert _compiles(result.fixed, "helper.py")
    assert analyze_source(result.fixed) == []
    assert [item.rule_id for item in result.applied] == ["ASB005"]


def test_fix_two_hop_helper_chain_only_wraps_async_call_site() -> None:
    source = (
        "import time\n"
        "def inner():\n"
        "    return time.sleep(1)\n"
        "def outer():\n"
        "    return inner()\n"
        "async def f():\n"
        "    return outer()\n"
    )
    result = fix_source(source, "chain.py")
    assert "await _asyncblock_asyncio.to_thread(outer)" in result.fixed
    # Helper bodies are sync functions. Their blocking calls remain as-is;
    # only the async boundary is moved to a worker thread.
    assert result.fixed.count("time.sleep(1)") == 1
    assert analyze_source(result.fixed) == []
    finding = result.applied[0]
    assert finding.rule_id == "ASB005"
    assert [item.target for item in finding.evidence] == ["outer", "inner", "time.sleep"]
    assert _compiles(result.fixed, "chain.py")


def test_fix_preserves_keyword_starred_and_multiline_arguments() -> None:
    source = (
        "import requests\n"
        "async def f(url, *args, **kwargs):\n"
        "    response = requests.post(\n"
        "        url,\n"
        "        *args,\n"
        "        timeout=5,\n"
        "        **kwargs,\n"
        "    )\n"
        "    return response\n"
    )
    result = fix_source(source, "args.py")
    assert result.changed
    assert "to_thread(requests.post," in result.fixed
    assert "url," in result.fixed
    assert "*args," in result.fixed
    assert "timeout=5," in result.fixed
    assert "**kwargs," in result.fixed
    assert _compiles(result.fixed, "args.py")
    assert analyze_source(result.fixed) == []


def test_fix_nested_blocking_calls_both_get_rewritten() -> None:
    source = "import time\nasync def f():\n    return time.sleep(time.sleep(0.1))\n"
    result = fix_source(source, "nested.py")
    assert result.changed
    assert result.fixed.count("to_thread(time.sleep") == 2
    assert _compiles(result.fixed, "nested.py")
    assert analyze_source(result.fixed) == []
    assert len(result.applied) == 2


def test_fix_skips_awaited_fstring_and_class_body_calls() -> None:
    source = (
        "import time\n"
        "async def outer():\n"
        "    await time.sleep(1)\n"
        "    text = f'{time.sleep(2)}'\n"
        "    class Local:\n"
        "        value = time.sleep(3)\n"
        "    return text, Local\n"
    )
    result = fix_source(source, "unsafe.py")
    assert result.changed is False
    assert result.applied == ()
    assert analyze_source(source)  # findings exist, so this is not a clean file
    assert all(not item.fixable for item in analyze_source(source))


def test_fix_respects_noqa_and_rule_selection() -> None:
    source = (
        "import time\n"
        "import requests\n"
        "async def f(url):\n"
        "    time.sleep(1)  # noqa: ASB001\n"
        "    requests.get(url)\n"
        "    time.sleep(2)\n"
    )
    suppressed = fix_source(source, "noqa.py")
    assert suppressed.fixed.count("to_thread(time.sleep") == 1
    assert "to_thread(time.sleep, 2)" in suppressed.fixed
    only_http = fix_source(
        source,
        "select.py",
        options=ScanOptions(select=frozenset({"ASB002"})),
    )
    assert only_http.fixed.count("to_thread(requests.get") == 1
    assert "to_thread(time.sleep" not in only_http.fixed
    only_helpers = fix_source(
        "import time\nasync def f():\n    time.sleep(1)\n",
        "select2.py",
        options=ScanOptions(select=frozenset({"ASB005"})),
    )
    assert only_helpers.changed is False


def test_fix_returns_unchanged_when_no_fixable_findings() -> None:
    source = "import time\nasync def f():\n    await time.sleep(1)\n"
    result = fix_source(source, "nothing.py")
    assert result.changed is False
    assert result.applied == ()
    assert result.skipped == ()
    assert result.error is None
    assert unified_diff(result, "nothing.py") == ""


def test_fix_does_not_add_duplicate_tool_import() -> None:
    source = (
        "import asyncio as _asyncblock_asyncio\n"
        "import requests\n"
        "async def f(url):\n"
        "    requests.get(url)\n"
        "    requests.post(url)\n"
    )
    result = fix_source(source, "imports.py")
    assert result.fixed.count("import asyncio as _asyncblock_asyncio") == 1
    assert result.fixed.count("to_thread(requests.") == 2
    assert _compiles(result.fixed, "imports.py")


def test_fix_declines_the_whole_file_when_fixed_source_does_not_compile(
    monkeypatch,
) -> None:
    source = "import time\nasync def f():\n    time.sleep(1)\n"
    calls = {"count": 0}

    def fake_compiles(text: str, filename: str) -> bool:
        calls["count"] += 1
        return calls["count"] == 1  # original compiles, fixed is "invalid"

    monkeypatch.setattr("asyncblock.fixer._compiles", fake_compiles)
    result = fix_source(source, "invalid.py")
    assert result.changed is False
    assert result.error == "fixed source does not compile; no changes returned"
    assert result.applied == ()
    assert result.skipped and "does not compile" in result.skipped[0][1]
    assert _compiles(source, "invalid.py")


def test_unified_diff_labels_and_changed_hunk() -> None:
    source = "import time\nasync def f():\n    time.sleep(1)\n"
    result = fix_source(source, "src/demo.py")
    patch = unified_diff(result, "src/demo.py")
    assert patch.startswith("--- a/src/demo.py\n+++ b/src/demo.py\n")
    assert "@@ " in patch
    assert "+import asyncio as _asyncblock_asyncio" in patch
    assert "+    (await _asyncblock_asyncio.to_thread(time.sleep, 1))" in patch
    assert "-    time.sleep(1)" in patch


def test_fixer_rule_catalogue_marks_only_reliable_rules_fixable() -> None:
    assert RULES["ASB004"].fixable is False
    assert {key for key, rule in RULES.items() if rule.fixable} == {
        "ASB001",
        "ASB002",
        "ASB003",
        "ASB005",
    }
