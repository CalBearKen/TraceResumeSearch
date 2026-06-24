"""gif_mood — CLIP text-side 512->64B (mirrors GifMemory). Text ingest + text query."""
from __future__ import annotations

from typing import Optional

from .base import FamilyStore, PREVIEW_CHARS


class GifMoodFamily(FamilyStore):
    name = "gif_mood"
    sig_bytes = 64
    sig_bits = 512
    encoder_name = "clip_vitb32_v1"

    def _encode_ingest(self, content):
        from .. import encoder_visual
        return encoder_visual.encode_text(content)

    def _encode_query(self, query):
        from .. import encoder_visual
        return encoder_visual.encode_text(query)

    def _quantize(self, vec):
        from .. import encoder_visual
        return encoder_visual.visual_quantize(vec)

    def _preview_of(self, content) -> Optional[str]:
        return content[:PREVIEW_CHARS] if isinstance(content, str) else None
