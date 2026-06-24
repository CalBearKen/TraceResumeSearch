"""TRACE engine: width-agnostic Hamming search.

`HammingEngine.search(index, query, k)` is the single kernel contract used by every
family store; the backend is either the in-process software path (native popcount via
ctypes, numpy fallback) or the FPGA path. This wraps the same algorithm as
trace_core.sricp — it does not reimplement quantization (that is encoder/family-specific).
"""
from __future__ import annotations

import ctypes

import numpy as np

from . import antitamper, loader

_lib: ctypes.CDLL | None = None
_lib_tried = False


def _native() -> ctypes.CDLL | None:
    global _lib, _lib_tried
    if not _lib_tried:
        _lib_tried = True
        lib = loader.load_engine_lib()
        if lib is not None:
            try:
                lib.hamming_batch.argtypes = [
                    ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                    ctypes.c_int, ctypes.c_int,
                ]
                lib.hamming_batch.restype = None
                _lib = lib
            except AttributeError:
                _lib = None
    return _lib


def hamming_batch(index: np.ndarray, query: np.ndarray) -> np.ndarray:
    """XOR + popcount over uint8[N, SIG_BYTES] index vs uint8[SIG_BYTES] query -> int32[N].

    Uses the native kernel when the row width is a whole number of uint64 words;
    otherwise (e.g. raw families whose ceil(D/8) is not a multiple of 8) falls back
    to numpy, which is bit-for-bit identical.
    """
    lib = _native()
    if lib is not None and index.ndim == 2 and index.shape[1] % 8 == 0 and len(index):
        idx = np.ascontiguousarray(index, dtype=np.uint8)
        q = np.ascontiguousarray(query, dtype=np.uint8)
        out = np.empty(idx.shape[0], dtype=np.int32)
        lib.hamming_batch(idx.ctypes.data, q.ctypes.data, out.ctypes.data,
                          int(idx.shape[0]), int(idx.shape[1] // 8))
        return out
    if len(index) == 0:
        return np.zeros(0, dtype=np.int32)
    xor = np.bitwise_xor(index, query[None, :])
    return np.unpackbits(xor, axis=1, bitorder="little").sum(axis=1).astype(np.int32)


class HammingEngine:
    """Search kernel handle. Same `search` method for software and FPGA backends."""

    def __init__(self, backend: str = "software") -> None:
        self.backend = backend
        self._fpga = None
        if backend == "fpga":
            from .fpga_backend import FpgaBackend
            self._fpga = FpgaBackend()
        # Software path: hamming_batch -> loader.load_engine_lib(), which transparently
        # returns the on-disk kernel (dev) or the decrypted-in-memory kernel (protected).
        antitamper.check()

    def search(self, index: np.ndarray, query: np.ndarray, k: int):
        """Return (order, dists): top-k row indices (ascending distance) and their distances.

        Tie-break matches the FPGA golden model / trace_core: equal distance -> lower
        row index first (stable sort over an argpartition prefix).
        """
        if self._fpga is not None:
            return self._fpga.search(index, query, k)
        n = len(index)
        if n == 0:
            return np.zeros(0, dtype=np.intp), np.zeros(0, dtype=np.int32)
        dists = hamming_batch(index, query)
        top_k = min(k, n)
        part = np.argpartition(dists, top_k - 1)[:top_k]
        order = part[np.argsort(dists[part], kind="stable")]
        return order, dists[order]

    def close(self) -> None:
        if self._fpga is not None:
            self._fpga.close()
        # The native kernel is process-global and shared across all indices; it is
        # released at interpreter exit (loader.release via atexit), NOT on per-index
        # close — tearing it down here would invalidate other live indices' mappings.
