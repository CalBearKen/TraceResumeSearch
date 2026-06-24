"""Public data models and exceptions for the TRACE SDK (Pydantic v2).

Surface frozen by TRACE_SDK_API_Spec.md §3 and §5. Field names and shapes are a
contract that agents depend on (see TRACE_Agent_Integration_Guide.md) — do not rename.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Family(str, Enum):
    """The five on-device index families, plus the bring-your-own `raw` family."""
    visual = "visual"
    text_dated = "text_dated"
    text_semantic = "text_semantic"
    gif_mood = "gif_mood"
    persona = "persona"
    raw = "raw"


# ── Result / status models ──────────────────────────────────────────────────────

class SearchResult(BaseModel):
    rank: int                          # 1-indexed
    memory_id: str
    hamming_distance: int
    confidence: float                  # (sig_bits/2 - h) / (sig_bits/2), clamped 0..1
    family: str
    label: str
    timestamp: Optional[float] = None
    preview: Optional[str] = None      # first ~200 chars of text, else None
    thumbnail_path: Optional[str] = None
    metadata: dict = Field(default_factory=dict)


class TimelineResult(BaseModel):
    record_id: str
    ts: float
    family: str
    label: Optional[str] = None
    preview: Optional[str] = None
    thumbnail_path: Optional[str] = None
    video_file: Optional[str] = None
    video_time_s: Optional[float] = None
    distance_from_pivot_s: float       # abs(ts - pivot)


class FamilyStats(BaseModel):
    family: str
    record_count: int
    index_bytes: int
    encoder: str                       # "clip_vitb32_v1" | "text_mpnet_v1" | "raw"
    sig_bytes: int                     # 64 or 96 (or ceil(D/8) for raw)
    timestamp_range: Optional[tuple[float, float]] = None


class IndexStatus(BaseModel):
    index_dir: str
    families: dict[str, FamilyStats]
    timeline_records: int
    total_records: int
    total_bytes: int
    license_status: str                # "valid"|"expiring"|"expired"|"offline_grace"
    last_checkin: Optional[float] = None


# ── Exceptions ──────────────────────────────────────────────────────────────────

class TraceError(Exception):
    """Base class for all TRACE SDK errors."""


class LicenseError(TraceError):
    """Raised when the license is invalid. `code` ∈ expired|revoked|machine_mismatch|no_license."""

    def __init__(self, message: str = "", *, code: str = "no_license"):
        super().__init__(message or code)
        self.code = code


class TamperError(TraceError):
    """Anti-tamper triggered; the engine region has been wiped."""


class IndexCorruptError(TraceError):
    """Index triplet is misaligned. `diagnosis` carries diagnose() output; try realign()."""

    def __init__(self, message: str = "", *, diagnosis: Optional[dict] = None):
        super().__init__(message)
        self.diagnosis = diagnosis or {}


class EncoderNotAvailableError(TraceError):
    """A required optional encoder dependency is not installed. `install_hint` shows the fix."""

    def __init__(self, message: str = "", *, install_hint: str = ""):
        super().__init__(message)
        self.install_hint = install_hint
