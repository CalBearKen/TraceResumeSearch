"""768D sentence-transformer encoder for SRICP Robot Memory Arena.

Uses sentence-transformers/all-mpnet-base-v2 which natively outputs 768D embeddings.
The encoder is deterministic: same text always produces the same float32[768] vector.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import List

import numpy as np

logger = logging.getLogger(__name__)

ENCODER_VERSION = "text_mpnet_v1"
EMBEDDING_DIM = 768


@lru_cache(maxsize=1)
def _get_model():
    """Lazy-load the sentence-transformer model (cached on first call)."""
    try:
        from sentence_transformers import SentenceTransformer
        logger.info("Loading sentence-transformers/all-mpnet-base-v2 ...")
        model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2")
        logger.info("Encoder loaded.")
        return model
    except ImportError as e:
        raise RuntimeError(
            "sentence-transformers is required. Install it with: pip install sentence-transformers"
        ) from e


def encode_text(text: str) -> np.ndarray:
    """Encode a text string to a float32[768] vector. Not L2-normalized."""
    model = _get_model()
    vec = model.encode(text, convert_to_numpy=True, normalize_embeddings=False)
    vec = vec.astype(np.float32)
    assert vec.shape == (EMBEDDING_DIM,), f"Expected 768D, got {vec.shape}"
    return vec


def encode_text_normalized(text: str) -> np.ndarray:
    """Encode and L2-normalize to unit sphere (used for cosine search)."""
    vec = encode_text(text)
    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec = vec / norm
    return vec


def encode_batch(texts: List[str], batch_size: int = 64, normalize: bool = False) -> np.ndarray:
    """Encode a batch of texts. Returns float32[N, 768]."""
    model = _get_model()
    vecs = model.encode(
        texts,
        batch_size=batch_size,
        convert_to_numpy=True,
        normalize_embeddings=normalize,
        show_progress_bar=len(texts) > 100,
    )
    return vecs.astype(np.float32)
