"""Probe deterministic fixes on the files that contain production findings.

The probe is read-only with respect to the extracted corpus: it writes diffs to
``study/results/fix_probe.json`` for inspection and never modifies upstream code.
"""

from __future__ import annotations

import difflib
import json
from pathlib import Path

from asyncblock.analyzer import ScanOptions, analyze_source, read_python_source
from asyncblock.fixer import fix_source

STUDY = Path(__file__).resolve().parent


def _compiles(source: str, filename: str) -> bool:
    try:
        compile(source, filename, "exec", dont_inherit=True)
    except (SyntaxError, ValueError):
        return False
    return True


def main() -> int:
    raw_reports = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((STUDY / "results" / "raw").glob("*.json"))
    ]
    probes: list[dict[str, object]] = []
    for report in raw_reports:
        project = report["project"]["name"]
        production = [item for item in report["findings"] if not item["is_test"]]
        for relative in sorted({item["path"] for item in production}):
            path = STUDY / "corpus" / project / relative
            source, _ = read_python_source(path)
            selected = [item for item in production if item["path"] == relative]
            result = fix_source(source, path=relative, options=ScanOptions())
            before = analyze_source(source, path=relative)
            after = analyze_source(result.fixed, path=relative) if result.changed else before
            probe: dict[str, object] = {
                "project": project,
                "path": relative,
                "finding_count": len(selected),
                "rule_ids": sorted({item["rule_id"] for item in selected}),
                "changed": result.changed,
                "applied": [item.rule_id for item in result.applied],
                "skipped": [list(item) for item in result.skipped],
                "error": result.error,
                "original_compiles": _compiles(source, relative),
                "fixed_compiles": _compiles(result.fixed, relative) if result.changed else None,
                "remaining_findings": len([item for item in after if not item.is_test]),
                "diff": "".join(
                    difflib.unified_diff(
                        source.splitlines(keepends=True),
                        result.fixed.splitlines(keepends=True),
                        fromfile=f"a/{project}/{relative}",
                        tofile=f"b/{project}/{relative}",
                        n=3,
                    )
                )
                if result.changed
                else "",
            }
            probes.append(probe)
            print(
                f"{project}/{relative}: changed={result.changed} applied={len(result.applied)} "
                f"error={result.error!r} compiles={probe['original_compiles']}->{probe['fixed_compiles']} "
                f"remaining={probe['remaining_findings']}"
            )
    output = STUDY / "results" / "fix_probe.json"
    output.write_text(json.dumps(probes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
