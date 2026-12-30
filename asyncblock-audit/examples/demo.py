"""Intentional event-loop blocking examples for an AsyncBlock live tour.

This file is a static demonstration. Running it performs deliberately blocking
work and tries to reach example.test; use a local test server if you really
need to execute it.
"""

from __future__ import annotations

import asyncio
import subprocess
import time

import requests


def legacy_status() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["python", "--version"],
        check=False,
        capture_output=True,
        text=True,
    )


def lookup(url: str) -> requests.Response:
    return requests.get(url, timeout=5)


async def fetch_with_legacy_helper(url: str) -> requests.Response:
    # ASB005 follows this sync helper to requests.get inside lookup().
    return lookup(url)


async def main() -> tuple[int, str | None, int]:
    # ASB001: this suspends the event-loop thread.
    time.sleep(0.1)

    # ASB002: synchronous HTTP on the event-loop thread.
    first = requests.get("https://example.test/", timeout=5)

    # Correctly offloaded: the request is referenced, not called, here.
    second = await asyncio.to_thread(requests.get, "https://example.test/", timeout=5)

    # ASB005: helper -> subprocess.run is a blocking path.
    status = legacy_status()
    return first.status_code, second.reason, status.returncode


if __name__ == "__main__":
    asyncio.run(main())
