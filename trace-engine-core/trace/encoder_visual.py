"""Lazy CLIP encoder (ViT-B/32, 512D) — wraps trace_core.clip_encoder.

Image and text share CLIP's joint 512-D space, so a text query can retrieve
visually similar frames (cross-modal). If the `visual` extra isn't installed,
raises EncoderNotAvailableError with an install hint.
"""
from __future__ import annotations

import numpy as np

from .models import EncoderNotAvailableError

CLIP_VERSION = "clip_vitb32_v1"
CLIP_DIM = 512
CLIP_SIG_BYTES = 64
_HINT = "pip install trace-sdk[visual]"


def available() -> bool:
    try:
        from trace_core.clip_encoder import CLIP_AVAILABLE
        return bool(CLIP_AVAILABLE)
    except Exception:
        return False


def _backend():
    if not available():
        raise EncoderNotAvailableError(
            "visual encoder (transformers/torch) is not installed", install_hint=_HINT
        )
    from trace_core import clip_encoder as _c
    return _c


def encode_image(image) -> np.ndarray:
    """PIL.Image -> float32[512], L2-normalized."""
    return _backend().encode_image(image)


def encode_text(text: str) -> np.ndarray:
    """text -> float32[512] in CLIP's joint space (text-side), L2-normalized."""
    return _backend().encode_text(text)


def visual_quantize(vec: np.ndarray) -> np.ndarray:
    """float32[512] -> uint8[64] sign-bit packed (pure numpy; no model needed)."""
    from trace_core.clip_encoder import visual_quantize as _vq
    return _vq(vec)
