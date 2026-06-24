"""SRICP sign quantizer — the immutable core of the algorithm.

Contract:
  Input:  float32[768]
  Rule:   bit_i = 1 if vector_i > 0 else 0   (zero maps to 0)
  Pack:   np.packbits(bits, bitorder='little')
  Output: uint8[96]  (exactly 96 bytes)

PCA-ITQ extension (software-only, FPGA path unchanged):
  If DATA_DIR contains pca_itq_mean.npy + pca_itq_R.npy, quantize() rotates
  the vector into the learned basis BEFORE sign().  The 96-byte packed output
  format is identical — only the sign() input changes.  The FPGA golden path
  is unaffected because it operates on already-packed signatures.

  Backward-compatibility: if rotation files are absent (or USE_ITQ_ROTATION=0),
  quantize() behaves exactly as the original sign(vec) implementation.
"""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np

EMBEDDING_DIM = 768
SIGNATURE_BYTES = 96

QUANTIZER_VERSION = "sricp_sign_v1"

# Environment override: set USE_ITQ_ROTATION=0 to disable even when files exist.
_USE_ITQ_ENV = os.environ.get("USE_ITQ_ROTATION", "1").strip() not in ("0", "false", "no")

# Lazy-loaded rotation (None = identity / not fitted)
_rotation_mean: np.ndarray | None = None
_rotation_R: np.ndarray | None = None
_rotation_loaded: bool = False  # True once we've tried to load


def _try_load_rotation() -> bool:
    """Try loading rotation from DATA_DIR.  Returns True if loaded."""
    global _rotation_mean, _rotation_R, _rotation_loaded
    if _rotation_loaded:
        return _rotation_mean is not None

    _rotation_loaded = True
    if not _USE_ITQ_ENV:
        return False

    try:
        from .config import DATA_DIR
        data_dir = Path(DATA_DIR)
    except Exception:
        return False

    mean_path = data_dir / "pca_itq_mean.npy"
    r_path = data_dir / "pca_itq_R.npy"
    if not mean_path.exists() or not r_path.exists():
        return False

    try:
        _rotation_mean = np.load(str(mean_path)).astype(np.float32)
        _rotation_R = np.load(str(r_path)).astype(np.float32)
        if _rotation_mean.shape != (EMBEDDING_DIM,) or _rotation_R.shape != (EMBEDDING_DIM, EMBEDDING_DIM):
            _rotation_mean = None
            _rotation_R = None
            return False
        return True
    except Exception:
        _rotation_mean = None
        _rotation_R = None
        return False


def reload_rotation() -> bool:
    """Force-reload rotation files from disk (useful after re-fitting ITQ)."""
    global _rotation_mean, _rotation_R, _rotation_loaded
    _rotation_mean = None
    _rotation_R = None
    _rotation_loaded = False
    return _try_load_rotation()


def rotation_is_active() -> bool:
    """Return True if a PCA-ITQ rotation is loaded and will be applied."""
    return _try_load_rotation()


def quantize(vec: np.ndarray) -> np.ndarray:
    """Convert a float32[768] vector to a 96-byte SRICP binary signature.

    If a PCA-ITQ rotation is fitted (pca_itq_mean.npy + pca_itq_R.npy exist in
    DATA_DIR), the vector is first rotated: v_rot = (vec - mean) @ R.
    Otherwise the original sign(vec) rule is used unchanged.

    The 96-byte packed format is identical in both cases.
    """
    if vec.dtype != np.float32:
        vec = vec.astype(np.float32)
    if vec.shape != (EMBEDDING_DIM,):
        raise ValueError(f"Expected shape ({EMBEDDING_DIM},), got {vec.shape}")

    if _try_load_rotation():
        vec = (vec - _rotation_mean) @ _rotation_R  # type: ignore[operator]

    bits = (vec > 0).astype(np.uint8)
    packed = np.packbits(bits, bitorder="little")
    assert packed.shape == (SIGNATURE_BYTES,), f"Packing error: expected 96 bytes, got {packed.shape}"
    return packed


def unpack(sig: np.ndarray) -> np.ndarray:
    """Unpack a 96-byte signature back to a 768-bit boolean array."""
    if sig.shape != (SIGNATURE_BYTES,):
        raise ValueError(f"Expected shape ({SIGNATURE_BYTES},), got {sig.shape}")
    return np.unpackbits(sig, bitorder="little")


def hamming_distance(a: np.ndarray, b: np.ndarray) -> int:
    """Compute the Hamming distance between two 96-byte signatures."""
    xor = np.bitwise_xor(a, b)
    return int(np.unpackbits(xor, bitorder="little").sum())


def hamming_distance_batch(index: np.ndarray, query: np.ndarray) -> np.ndarray:
    """Compute Hamming distances from query to all rows in index.

    Args:
        index: uint8[N, 96] binary index
        query: uint8[96] query signature

    Returns:
        int32[N] Hamming distances
    """
    xor = np.bitwise_xor(index, query[None, :])
    distances = np.unpackbits(xor, axis=1, bitorder="little").sum(axis=1)
    return distances.astype(np.int32)


def signature_to_hex(sig: np.ndarray) -> str:
    return sig.tobytes().hex()


def hex_to_signature(hex_str: str) -> np.ndarray:
    return np.frombuffer(bytes.fromhex(hex_str), dtype=np.uint8).copy()
