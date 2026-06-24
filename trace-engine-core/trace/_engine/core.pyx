# cython: language_level=3
"""Compiled engine wrapper.

In the protected build (Phase 7) this module is Cythonized to core.{so,pyd}, then
AES-256-GCM encrypted into _engine_blob.bin; only the blob + native lib ship in the
wheel. It contains ONLY the Python-visible wrapper and calls the native Hamming
kernel via ctypes (not a Cython C-link), so the C source is never embedded.

On the unprotected dev path this file is not imported — trace._engine.hamming_batch
provides the identical pure-Python implementation.
"""
import ctypes

import numpy as np

from . import loader

_lib = None
_lib_tried = False


def _native():
    global _lib, _lib_tried
    if not _lib_tried:
        _lib_tried = True
        lib = loader.load_engine_lib()
        if lib is not None:
            lib.hamming_batch.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_int, ctypes.c_int,
            ]
            lib.hamming_batch.restype = None
            _lib = lib
    return _lib


cpdef object hamming_batch(object index, object query):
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
