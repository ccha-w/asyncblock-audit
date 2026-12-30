"""Resolve the latest stable release of each study repository to a pinned manifest.

This script uses the public GitHub REST API and needs network access. The
committed ``corpus.json`` is the authoritative snapshot; rerun this file only
when deliberately refreshing the study.
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

PROJECTS = [
    ("aio-libs/aiohttp", "async"),
    ("encode/httpx", "async"),
    ("encode/starlette", "async"),
    ("fastapi/fastapi", "async"),
    ("encode/uvicorn", "async"),
    ("agronholm/anyio", "async"),
    ("pallets/quart", "async"),
    ("python-trio/trio", "async"),
    ("graphql-python/graphql-core", "async"),
    ("MagicStack/asyncpg", "async"),
    ("pytest-dev/pytest-asyncio", "async"),
    ("litestar-org/litestar", "async"),
    ("pydantic/pydantic", "async"),
    ("tortoise/tortoise-orm", "async"),
    ("aiogram/aiogram", "async"),
    ("redis/redis-py", "async"),
    ("pallets/flask", "sync-control"),
    ("psf/requests", "sync-control"),
]


def _get_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "asyncblock-course-project",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def _get_bytes(url: str) -> bytes:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "asyncblock-course-project"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def resolve(*, refresh: bool = False) -> list[dict[str, str | int]]:
    path = Path(__file__).with_name("corpus.json")
    existing: dict[str, dict] = {}
    if path.exists() and not refresh:
        previous = json.loads(path.read_text(encoding="utf-8"))
        existing = {item["repo"]: item for item in previous.get("projects", [])}
    manifest: list[dict[str, str | int]] = []
    for repo, group in PROJECTS:
        if repo in existing:
            manifest.append(existing[repo])
            print(f"{existing[repo]['name']:18} {existing[repo]['tag']:12} (cached)", flush=True)
            continue
        release = _get_json(f"https://api.github.com/repos/{repo}/releases/latest")
        tag = release["tag_name"]
        if release.get("prerelease"):
            raise RuntimeError(f"latest release for {repo} is a prerelease: {tag}")
        commit_info = _get_json(f"https://api.github.com/repos/{repo}/commits/{tag}")
        commit = commit_info["sha"]
        archive_url = f"https://codeload.github.com/{repo}/tar.gz/refs/tags/{tag}"
        archive = _get_bytes(archive_url)
        name = repo.split("/")[1]
        cache = Path(__file__).resolve().parent / ".cache" / "archives" / f"{name}-{tag}.tar.gz"
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(archive)
        entry: dict[str, str | int] = {
            "name": name,
            "repo": repo,
            "group": group,
            "tag": tag,
            "commit": commit,
            "commit_date": commit_info["commit"]["committer"]["date"],
            "release_published_at": release["published_at"],
            "archive_url": archive_url,
            "archive_bytes": len(archive),
            "archive_sha256": hashlib.sha256(archive).hexdigest(),
        }
        manifest.append(entry)
        print(f"{name:18} {tag:12} {commit[:12]}  {len(archive):>8} bytes", flush=True)
    return manifest


def main() -> int:
    manifest = resolve(refresh="--refresh" in sys.argv[1:])
    payload = {
        "study": "AsyncBlock cross-project audit",
        "snapshot_date": datetime.now().astimezone().date().isoformat(),
        "selection": (
            "Latest stable GitHub release at snapshot time; 16 async-focused or mixed "
            "projects and 2 sync-only controls. Five projects were added as an extension "
            "after the initial 13-project scan showed very few production findings."
        ),
        "projects": manifest,
    }
    output = Path(__file__).with_name("corpus.json")
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output} with {len(manifest)} projects")
    return 0


if __name__ == "__main__":
    sys.exit(main())
