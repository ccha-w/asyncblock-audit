"""AsyncBlock: scope-aware static auditing for blocking calls in async Python code."""

from ._version import __version__
from .analyzer import analyze_source, scan_paths
from .models import Finding, ScanReport
from .rules import RULES

__all__ = ["Finding", "RULES", "ScanReport", "__version__", "analyze_source", "scan_paths"]
