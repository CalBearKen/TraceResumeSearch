"""Family store registry + factory."""
from __future__ import annotations

from .base import FamilyStore
from .gif_mood import GifMoodFamily
from .persona import PersonaFamily
from .raw import RawFamily
from .text_dated import TextDatedFamily
from .text_semantic import TextSemanticFamily
from .visual import VisualFamily

FAMILY_CLASSES: dict[str, type[FamilyStore]] = {
    "visual": VisualFamily,
    "text_dated": TextDatedFamily,
    "text_semantic": TextSemanticFamily,
    "gif_mood": GifMoodFamily,
    "persona": PersonaFamily,
    "raw": RawFamily,
}


def make_family(name: str, index_dir, engine, timeline) -> FamilyStore:
    try:
        cls = FAMILY_CLASSES[name]
    except KeyError:
        raise ValueError(
            f"unknown family '{name}'. Valid families: {sorted(FAMILY_CLASSES)}"
        )
    return cls(index_dir, engine, timeline)


__all__ = ["FamilyStore", "FAMILY_CLASSES", "make_family"]
