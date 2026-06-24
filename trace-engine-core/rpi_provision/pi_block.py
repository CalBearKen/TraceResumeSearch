#!/usr/bin/env python3
"""Batched query throughput: naive (loop hamming_topk) vs index L2 cache-blocking."""
import ctypes, os, time
import numpy as np

WORDS = 12; SIG = WORDS * 8; K = 10
N = 1_000_000; M = 32
lib = ctypes.CDLL(os.path.expanduser("~/trace/native/_sricp_hamming.so"))
lib.hamming_topk.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk.restype = None
lib.hamming_topk_multi.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk_multi.restype = None

rng = np.random.default_rng(0xBEEF)
index = np.ascontiguousarray(rng.integers(0, 256, (N, SIG), dtype=np.uint8))
queries = np.ascontiguousarray(rng.integers(0, 256, (M, SIG), dtype=np.uint8))
ic = ctypes.c_void_p(index.ctypes.data)
qc = ctypes.c_void_p(queries.ctypes.data)


def naive():
    ids = np.empty((M, K), dtype=np.int32); ds = np.empty((M, K), dtype=np.int32)
    bq, bi, bd = queries.ctypes.data, ids.ctypes.data, ds.ctypes.data
    for q in range(M):
        lib.hamming_topk(ic, ctypes.c_void_p(bq + q * SIG), N, WORDS, K,
                         ctypes.c_void_p(bi + q * K * 4), ctypes.c_void_p(bd + q * K * 4))
    return ds


def blocked(tile):
    ids = np.empty((M, K), dtype=np.int32); ds = np.empty((M, K), dtype=np.int32)
    lib.hamming_topk_multi(ic, qc, N, WORDS, M, K, tile,
                           ctypes.c_void_p(ids.ctypes.data), ctypes.c_void_p(ds.ctypes.data))
    return ds


dn = naive(); db = blocked(2048)
ok = all(np.array_equal(np.sort(dn[q]), np.sort(db[q])) for q in range(M))
print(f"correctness: blocked(tile=2048) == naive for all {M} queries: {ok}")


def bench(fn, *a, reps=4):
    fn(*a)
    best = float("inf")
    for _ in range(reps):
        t = time.perf_counter(); fn(*a); best = min(best, time.perf_counter() - t)
    return best


print(f"\nN={N:,}  M={M} queries  k={K}   (512 KB L2)")
tn = bench(naive)
print(f"  naive (M x full scan)   : {tn*1e3:8.1f} ms   {M/tn:7.1f} q/s   (baseline)")
for tile in (N, 8192, 4096, 3072, 2048, 1024, 512):
    tb = bench(blocked, tile)
    tag = "no-block (tile=N)" if tile == N else f"tile={tile} (~{tile*SIG//1024} KB)"
    print(f"  blocked {tag:>20}: {tb*1e3:8.1f} ms   {M/tb:7.1f} q/s   {tn/tb:5.2f}x")
