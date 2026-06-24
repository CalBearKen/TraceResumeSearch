#!/usr/bin/env python3
"""Validate + benchmark BOTH signature widths on the Pi:
   512-bit / 64 B (words=8, CLIP visual, the default) and
   768-bit / 96 B (words=12, mpnet text, the FPGA-golden width)."""
import ctypes, os, time
import numpy as np

lib = ctypes.CDLL(os.path.expanduser("~/trace/native/_sricp_hamming.so"))
lib.hamming_batch.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_int] * 2
lib.hamming_batch.restype = None
lib.hamming_topk.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk.restype = None
rng = np.random.default_rng(0xBEEF)
K = 10


def numpy_hamming(index, query):                      # unambiguous reference
    x = np.bitwise_xor(index, query[None, :])
    return np.unpackbits(x, axis=1).sum(axis=1).astype(np.int32)


def run_width(words):
    SIG, bits = words * 8, words * 64
    print(f"\n===== {bits}-bit / {SIG}-byte  (words={words}) =====")
    query = np.ascontiguousarray(rng.integers(0, 256, SIG, dtype=np.uint8))
    qc = ctypes.c_void_p(query.ctypes.data)

    idx = np.ascontiguousarray(rng.integers(0, 256, (5000, SIG), dtype=np.uint8))
    out = np.empty(5000, dtype=np.int32)
    lib.hamming_batch(ctypes.c_void_p(idx.ctypes.data), qc, ctypes.c_void_p(out.ctypes.data), 5000, words)
    ref = numpy_hamming(idx, query)
    batch_ok = np.array_equal(out, ref)
    ids = np.empty(K, dtype=np.int32); ds = np.empty(K, dtype=np.int32)
    lib.hamming_topk(ctypes.c_void_p(idx.ctypes.data), qc, 5000, words, K,
                     ctypes.c_void_p(ids.ctypes.data), ctypes.c_void_p(ds.ctypes.data))
    topk_ok = np.array_equal(np.sort(ds), np.sort(np.partition(ref, K)[:K]))
    print(f"  correctness: hamming_batch==numpy:{batch_ok}   hamming_topk==numpy k-smallest:{topk_ok}")

    print(f"  {'N':>9} {'scan ms':>9} {'Mp/s':>7} {'GB/s':>6} {'full+topk ms':>13}")
    for n in (10_000, 100_000, 1_000_000):
        index = np.ascontiguousarray(rng.integers(0, 256, (n, SIG), dtype=np.uint8))
        ic = ctypes.c_void_p(index.ctypes.data)
        out = np.empty(n, dtype=np.int32); oc = ctypes.c_void_p(out.ctypes.data)
        lib.hamming_batch(ic, qc, oc, n, words)
        s = float("inf")
        for _ in range(7):
            t = time.perf_counter(); lib.hamming_batch(ic, qc, oc, n, words); s = min(s, time.perf_counter() - t)
        idc = ctypes.c_void_p(ids.ctypes.data); dsc = ctypes.c_void_p(ds.ctypes.data)
        lib.hamming_topk(ic, qc, n, words, K, idc, dsc)
        f = float("inf")
        for _ in range(7):
            t = time.perf_counter(); lib.hamming_topk(ic, qc, n, words, K, idc, dsc); f = min(f, time.perf_counter() - t)
        print(f"  {n:>9} {s*1e3:>9.2f} {n/s/1e6:>7.1f} {index.nbytes/s/1e9:>6.2f} {f*1e3:>13.2f}")
        del index


run_width(8)     # 512-bit / 64 B  — DEFAULT (CLIP visual / original SRICP)
run_width(12)    # 768-bit / 96 B  — FPGA-golden (mpnet text)
print("\n(512-bit is the lighter default; 768-bit is the frozen FPGA golden width.)")
