"""text_dated — mpnet 768->96B, timestamp REQUIRED (ValueError if None)."""
from __future__ import annotations

from .base import TextFamilyStore


class TextDatedFamily(TextFamilyStore):
    name = "text_dated"
    requires_timestamp = True
