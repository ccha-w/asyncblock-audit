"""Validate manual-review coverage and write its summary counts."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

STUDY = Path(__file__).resolve().parent
RESULTS = STUDY / "results"


def _read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> int:
    findings = _read(RESULTS / "production_findings.csv")
    reviews = _read(STUDY / "manual_review.csv")
    expected = {f"{row['project']}:{row['fingerprint']}" for row in findings}
    reviewed = [f"{row['project']}:{row['fingerprint']}" for row in reviews]
    if len(reviewed) != len(set(reviewed)):
        raise SystemExit("duplicate manual-review key")
    missing = sorted(expected - set(reviewed))
    extra = sorted(set(reviewed) - expected)
    if missing or extra:
        raise SystemExit(f"manual-review coverage mismatch: missing={missing}, extra={extra}")
    decisions = Counter(row["decision"] for row in reviews)
    scopes = Counter(row["scope"] for row in reviews)
    actionability = Counter(row["actionability"] for row in reviews)
    total = len(reviews)
    confirmed = decisions.get("true_positive", 0)
    payload = {
        "reviewed": total,
        "expected": len(expected),
        "decisions": dict(sorted(decisions.items())),
        "scopes": dict(sorted(scopes.items())),
        "actionability": dict(sorted(actionability.items())),
        "precision": confirmed / total if total else None,
        "library_actionable": sum(
            1
            for row in reviews
            if row["decision"] == "true_positive"
            and row["scope"] == "library"
            and row["actionability"] in {"high", "medium"}
        ),
    }
    (RESULTS / "manual_review_summary.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
