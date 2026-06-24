"""text_semantic — mpnet 768->96B, always undated (ts forced to 0.0, tier=undated).

Excluded from recall_at_time's timestamp window (ts=0 rows are skipped by the
timeline), but fully searchable semantically.
"""
from __future__ import annotations

from .base import TextFamilyStore


class TextSemanticFamily(TextFamilyStore):
    name = "text_semantic"
    force_undated = True
