"""TRACE SDK — local-first binary vector search.

Public surface (TRACE_SDK_API_Spec.md §1). Engine algorithms are wrapped from the
trace_core package; this layer adds families, timeline recall, CLI, MCP, and licensing.
"""
from __future__ import annotations

from .index import TraceIndex
from .models import (
    EncoderNotAvailableError,
    Family,
    FamilyStats,
    IndexCorruptError,
    IndexStatus,
    LicenseError,
    SearchResult,
    TamperError,
    TimelineResult,
    TraceError,
)

__version__ = "0.1.0"

__all__ = [
    "TraceIndex",
    "SearchResult",
    "TimelineResult",
    "IndexStatus",
    "FamilyStats",
    "Family",
    "TraceError",
    "LicenseError",
    "TamperError",
    "IndexCorruptError",
    "EncoderNotAvailableError",
    "__version__",
]
