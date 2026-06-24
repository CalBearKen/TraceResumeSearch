"""Lazy text encoder (all-mpnet-base-v2, 768D) — wraps trace_core.encoder.

Models load on first encode. If the `text` extra isn't installed, raises
EncoderNotAvailableError with an install hint rather than a bare ImportError.
"""
from __future__ import annotations

from typing import List

import numpy as np

from .models import EncoderNotAvailableError

ENCODER_VERSION = "text_mpnet_v1"
EMBEDDING_DIM = 768
_HINT = "pip install trace-sdk[text]"


def available() -> bool:
    try:
        import sentence_transformers  # noqa: F401
        return True
    except Exception:
        return False


def _backend():
    if not available():
        raise EncoderNotAvailableError(
            "text encoder (sentence-transformers) is not installed", install_hint=_HINT
        )
    from trace_core import encoder as _e
    return _e


def encode_text(text: str) -> np.ndarray:
    """text -> float32[768] (not L2-normalized; sign-bit quantization is scale-free)."""
    return _backend().encode_text(text)


def encode_batch(texts: List[str], batch_size: int = 64) -> np.ndarray:
    """texts -> float32[N, 768] using the encoder's batched path."""
    return _backend().encode_batch(texts, batch_size=batch_size, normalize=False)
