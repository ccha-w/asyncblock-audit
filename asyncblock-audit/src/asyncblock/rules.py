"""Rule catalogue and blocking-API target index.

Keeping the catalogue as data makes selection, documentation and reporting
consistent across the CLI, JSON, SARIF and HTML outputs.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    slug: str
    title: str
    category: str
    severity: str
    confidence: str
    fixable: bool
    targets: tuple[str, ...]
    description: str
    guidance: str


RULES: dict[str, Rule] = {
    "ASB001": Rule(
        id="ASB001",
        slug="blocking-sleep",
        title="Blocking sleep in async function",
        category="sleep",
        severity="medium",
        confidence="high",
        fixable=True,
        targets=("time.sleep",),
        description="time.sleep() suspends the thread running the event loop.",
        guidance="Use asyncio.sleep() for delays, or asyncio.to_thread(time.sleep, ...) when a genuinely blocking wait is required.",
    ),
    "ASB002": Rule(
        id="ASB002",
        slug="sync-http",
        title="Synchronous HTTP call in async function",
        category="sync-http",
        severity="high",
        confidence="high",
        fixable=True,
        targets=(
            "requests.request",
            "requests.get",
            "requests.options",
            "requests.head",
            "requests.post",
            "requests.put",
            "requests.patch",
            "requests.delete",
            "httpx.request",
            "httpx.get",
            "httpx.options",
            "httpx.head",
            "httpx.post",
            "httpx.put",
            "httpx.patch",
            "httpx.delete",
            "httpx.stream",
            "urllib.request.urlopen",
            "urllib.request.urlretrieve",
        ),
        description="Top-level requests/httpx helpers and urllib.request calls wait synchronously for network I/O.",
        guidance="Use an asynchronous client (for example httpx.AsyncClient or aiohttp.ClientSession), or isolate a legacy call with asyncio.to_thread().",
    ),
    "ASB003": Rule(
        id="ASB003",
        slug="blocking-subprocess",
        title="Synchronous process or wait call in async function",
        category="subprocess",
        severity="high",
        confidence="high",
        fixable=True,
        targets=(
            "subprocess.run",
            "subprocess.call",
            "subprocess.check_call",
            "subprocess.check_output",
            "subprocess.getoutput",
            "subprocess.getstatusoutput",
            "os.system",
            "os.popen",
            "os.wait",
            "os.waitpid",
        ),
        description="These calls wait for an external process or child and block the event-loop thread.",
        guidance="Use asyncio.create_subprocess_exec/shell and await the process, or move a small legacy helper to asyncio.to_thread().",
    ),
    "ASB004": Rule(
        id="ASB004",
        slug="blocking-file-io",
        title="Synchronous file open in async function",
        category="filesystem",
        severity="low",
        confidence="medium",
        fixable=False,
        targets=("builtins.open", "io.open", "codecs.open"),
        description="Opening or reading a file synchronously can block the event loop, especially on slow or network filesystems.",
        guidance="Use a native async file API or run the complete blocking file operation in a worker thread; do not call open() eagerly as an argument to asyncio.to_thread().",
    ),
    "ASB005": Rule(
        id="ASB005",
        slug="blocking-sync-helper",
        title="Async function reaches blocking call through sync helper",
        category="sync-helper",
        severity="high",
        confidence="medium",
        fixable=True,
        targets=(),
        description="A local synchronous helper called from an async function directly or transitively reaches a blocking call.",
        guidance="Make the complete helper path asynchronous, or run the synchronous helper in a worker thread with asyncio.to_thread() and await it.",
    ),
}

TARGET_RULES: dict[str, Rule] = {
    target: RULES[rule_id] for rule_id, rule in RULES.items() for target in rule.targets
}

CATEGORY_LABELS = {
    "sleep": "阻塞休眠",
    "sync-http": "同步网络请求",
    "subprocess": "同步进程等待",
    "filesystem": "同步文件 I/O",
    "sync-helper": "同步辅助函数",
}

SEVERITIES = ("low", "medium", "high")
SEVERITY_LABELS = {"high": "高", "medium": "中", "low": "低"}


def rule_by_selector(selector: str) -> list[Rule]:
    """Expand a rule id, slug or category into matching rules."""

    key = selector.strip()
    if key in RULES:
        return [RULES[key]]
    matches = [rule for rule in RULES.values() if rule.slug == key or rule.category == key]
    if not matches:
        known = ", ".join(RULES)
        raise ValueError(f"unknown rule or category {selector!r}; expected one of: {known}")
    return matches


def expand_selectors(selectors: list[str] | tuple[str, ...] | set[str] | None) -> frozenset[str]:
    if not selectors:
        return frozenset(RULES)
    result: set[str] = set()
    for selector in selectors:
        result.update(rule.id for rule in rule_by_selector(selector))
    return frozenset(result)
