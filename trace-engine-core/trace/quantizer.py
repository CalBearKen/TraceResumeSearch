"""Quantizer surface — thin re-export of the canonical trace_core logic.

Do not reimplement the algorithm: text uses trace_core.quantizer.quantize (768->96B,
with the optional PCA-ITQ rotation); visual uses clip_encoder.visual_quantize (512->64B);
raw uses the same sign-bit rule at any dimension (D->ceil(D/8) bytes). The version tag
QUANTIZER_VERSION must appear in every family's metadata.
"""
from __future__ import annotations

import numpy as np

from trace_core.quantizer import (  # noqa: F401
    QUANTIZER_VERSION,
    hamming_distance,
    hamming_distance_batch,
    hex_to_signature,
    signature_to_hex,
    unpack,
)
from trace_core.quantizer import quantize as quantize_text  # 768 -> 96B (+ITQ)


def quantize_raw(vec: np.ndarray) -> np.ndarray:
    """Sign-bit quantize a float32[D] vector to uint8[ceil(D/8)] (little-endian)."""
    if vec.dtype != np.float32:
        vec = vec.astype(np.float32)
    if vec.ndim != 1:
        raise ValueError(f"expected a 1-D vector, got shape {vec.shape}")
    return np.packbits((vec > 0).astype(np.uint8), bitorder="little")
