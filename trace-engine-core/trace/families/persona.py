"""persona — mpnet 768->96B, timestamp optional; metadata may carry a `role`."""
from __future__ import annotations

from .base import TextFamilyStore


class PersonaFamily(TextFamilyStore):
    name = "persona"
