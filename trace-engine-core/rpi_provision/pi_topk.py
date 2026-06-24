#!/usr/bin/env python3
"""Validate + benchmark single-pass hamming_topk vs hamming_batch+argpartition."""
import ctypes, os, time
import numpy as np

WORDS = 12; SIG = WORDS * 8; K = 10
lib = ctypes.CDLL(os.path.expanduser("~/trace/native/_sricp_hamming.so"))
lib.hamming_batch.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_int] * 2
lib.hamming_batch.restype = None
lib.hamming_topk.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk.restype = None
rng = np.random.default_rng(0xBEEF)
query = np.ascontiguousarray(rng.integers(0, 256, SIG, dtype=np.uint8))
qc = ctypes.c_void_p(query.ctypes.data)


def old_path(index):
    n = index.shape[0]; out = np.empty(n, dtype=np.int32)
    lib.hamming_batch(ctypes.c_void_p(index.ctypes.data), qc,
                      ctypes.c_void_p(out.ctypes.data), n, WORDS)
    idx = np.argpartition(out, K)[:K]
    return out[idx]


def new_path(index):
    n = index.shape[0]
    ids = np.empty(K, dtype=np.int32); dists = np.empty(K, dtype=np.int32)
    lib.hamming_topk(ctypes.c_void_p(index.ctypes.data), qc, n, WORDS, K,
                     ctypes.c_void_p(ids.ctypes.data), ctypes.c_void_p(dists.ctypes.data))
    return dists


print("== correctness: C top-k distance set == numpy k-smallest ==")
allok = True
for n in (1000, 50000, 250000):
    index = np.ascontiguousarray(rng.integers(0, 256, (n, SIG), dtype=np.uint8))
    a = np.sort(old_path(index)); b = np.sort(new_path(index))
    m = np.array_equal(a, b); allok &= m
    print(f"   N={n:>7}: match={m}   k-smallest dists={b.tolist()}")
    del index
print("   >>> ALL MATCH" if allok else "   >>> *** MISMATCH ***")


def bench(fn, index, reps=7):
    fn(index)
    best = float("inf")
    for _ in range(reps):
        t = time.perf_counter(); fn(index); best = min(best, time.perf_counter() - t)
    return best


print("\n== full-search latency, 1-core: old (batch+argpartition) vs new (hamming_topk) ==")
print(f"{'N':>9} {'old ms':>9} {'new ms':>9} {'speedup':>8}")
for n in (10_000, 100_000, 1_000_000):
    index = np.ascontiguousarray(rng.integers(0, 256, (n, SIG), dtype=np.uint8))
    told = bench(old_path, index); tnew = bench(new_path, index)
    print(f"{n:>9} {told*1e3:>9.2f} {tnew*1e3:>9.2f} {told/tnew:>7.2f}x")
    del index
