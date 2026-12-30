"""Download, verify and extract the pinned project archives into ``study/corpus``."""

from __future__ import annotations

import hashlib
import json
import posixpath
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

STUDY = Path(__file__).resolve().parent


def _download(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "asyncblock-course-project"})
    with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as stream:
        shutil.copyfileobj(response, stream)


def _safe_extract(archive: tarfile.TarFile, destination: Path) -> None:
    destination_resolved = destination.resolve()
    regular: list[tarfile.TarInfo] = []
    links: dict[str, str] = {}
    for member in archive.getmembers():
        normalized = posixpath.normpath(member.name.replace("\\", "/"))
        if normalized.startswith("../") or normalized == ".." or normalized.startswith("/"):
            raise RuntimeError(f"unsafe archive member: {member.name}")
        if member.issym() or member.islnk():
            linkname = member.linkname.replace("\\", "/")
            if member.issym():
                linked = posixpath.normpath(posixpath.join(posixpath.dirname(normalized), linkname))
            else:
                linked = posixpath.normpath(linkname)
            if linked.startswith("../") or linked == ".." or linked.startswith("/"):
                raise RuntimeError(f"unsafe link target: {member.name} -> {member.linkname}")
            links[normalized] = linked
            continue
        if not (member.isfile() or member.isdir()):
            raise RuntimeError(f"unsupported archive member: {member.name}")
        regular.append(member)

    # Extract only regular files/directories. Git archives may contain relative
    # symlinks (for example requirements/pyproject.toml); turn those into
    # ordinary copies so extraction works without symlink privileges on Windows.
    for member in regular:
        target = destination / member.name
        if not target.resolve().is_relative_to(destination_resolved):
            raise RuntimeError(f"unsafe archive member: {member.name}")
        if member.isdir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        extracted = archive.extractfile(member)
        if extracted is None:
            raise RuntimeError(f"cannot read archive member: {member.name}")
        with extracted, target.open("wb") as stream:
            shutil.copyfileobj(extracted, stream)

    regular_names = {
        posixpath.normpath(member.name.replace("\\", "/")) for member in regular if member.isfile()
    }
    regular_dirs = {
        posixpath.normpath(member.name.replace("\\", "/")) for member in regular if member.isdir()
    }

    def resolve_link(relative: str, seen: frozenset[str]) -> str:
        if relative in seen:
            raise RuntimeError(f"cyclic archive link: {relative}")
        if relative in links:
            return resolve_link(links[relative], seen | {relative})
        if relative not in regular_names and relative not in regular_dirs:
            raise RuntimeError(f"archive link points to a missing path: {relative}")
        return relative

    for link_path, linked in links.items():
        source_relative = resolve_link(linked, frozenset({link_path}))
        target = destination / link_path
        if source_relative in regular_dirs:
            shutil.copytree(destination / source_relative, target, dirs_exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(destination / source_relative, target)


def fetch(project: dict, *, force: bool = False) -> Path:
    name = str(project["name"])
    destination = STUDY / "corpus" / name
    (STUDY / "corpus").mkdir(parents=True, exist_ok=True)
    if destination.is_dir() and not force:
        print(f"{name}: already extracted")
        return destination
    cache = STUDY / ".cache" / "archives" / f"{name}-{project['tag']}.tar.gz"
    if not cache.exists():
        print(f"{name}: downloading {project['archive_url']}")
        _download(str(project["archive_url"]), cache)
    digest = hashlib.sha256(cache.read_bytes()).hexdigest()
    if digest != project["archive_sha256"]:
        raise RuntimeError(f"{name}: archive hash mismatch ({digest})")
    with tempfile.TemporaryDirectory(dir=STUDY / "corpus") as temp_name:
        temp = Path(temp_name)
        with tarfile.open(cache, "r:gz") as archive:
            _safe_extract(archive, temp)
        children = [item for item in temp.iterdir() if item.is_dir()]
        if len(children) != 1:
            raise RuntimeError(f"{name}: expected one top-level archive directory")
        if destination.exists():
            shutil.rmtree(destination)
        children[0].rename(destination)
    print(f"{name}: extracted to {destination}")
    return destination


def main() -> int:
    manifest = json.loads((STUDY / "corpus.json").read_text(encoding="utf-8"))
    force = "--force" in sys.argv[1:]
    for project in manifest["projects"]:
        fetch(project, force=force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
