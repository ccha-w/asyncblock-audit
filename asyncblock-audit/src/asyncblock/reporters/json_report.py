from __future__ import annotations

import json

from ..models import ScanReport


def to_json(report: ScanReport) -> str:
    return json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n"
