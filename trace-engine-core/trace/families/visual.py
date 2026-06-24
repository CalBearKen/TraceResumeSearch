"""visual — CLIP ViT-B/32 512->64B. Ingests images; cross-modal text OR image query.

Auto-saves a 160x120 JPEG thumbnail per record (mirrors visual_memory.save_thumbnail).
"""
from __future__ import annotations

from typing import Optional

from .base import FamilyStore


class VisualFamily(FamilyStore):
    name = "visual"
    sig_bytes = 64
    sig_bits = 512
    encoder_name = "clip_vitb32_v1"

    def __init__(self, index_dir, engine, timeline) -> None:
        super().__init__(index_dir, engine, timeline)
        self.thumbnails_dir = self.index_dir / "thumbnails"
        self.thumbnails_dir.mkdir(parents=True, exist_ok=True)

    def _load_image(self, content):
        from PIL import Image
        if hasattr(content, "convert"):  # already a PIL.Image
            return content
        return Image.open(content).convert("RGB")

    def _encode_ingest(self, content):
        from .. import encoder_visual
        return encoder_visual.encode_image(self._load_image(content))

    def _encode_query(self, query):
        from .. import encoder_visual
        if isinstance(query, str):
            return encoder_visual.encode_text(query)   # cross-modal: text -> images
        return encoder_visual.encode_image(self._load_image(query))

    def _quantize(self, vec):
        from .. import encoder_visual
        return encoder_visual.visual_quantize(vec)

    def _thumbnail_of(self, content, memory_id: str, save: bool = True) -> Optional[str]:
        if not save:
            return None
        try:
            img = self._load_image(content).convert("RGB").resize((160, 120))
            out = self.thumbnails_dir / f"{memory_id}.jpg"
            img.save(out, "JPEG", quality=80)
            return str(out)
        except Exception:
            return None
