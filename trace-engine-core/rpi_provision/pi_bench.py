#!/usr/bin/env python3
"""Real Pi Zero 2 W throughput: single-core vs 4-core sharded Hamming scan.

Measures the native kernel (NEON CNT) over the 32x-compressed binary index at
several index sizes. 4-core path splits the index into contiguous shards and
runs one hamming_batch per Python thread; the ctypes C call releases the GIL,
so the shards run truly in parallel. Uses offset pointers (no shard copies) to
stay within the Zero 2 W's 512 MB.
"""
import ctypes, os, time, threading
import numpy as np

WORDS = 12              # 768-bit signature
SIG = WORDS * 8         # 96 bytes/row
SO = os.path.expanduser("~/trace/native/_sricp_hamming.so")

lib = ctypes.CDLL(SO)
lib.hamming_batch.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                              ctypes.c_int, ctypes.c_int]
lib.hamming_batch.restype = None


def bench_single(index, qc, reps=7):
    n = index.shape[0]
    out = np.empty(n, dtype=np.int32)
    ic = ctypes.c_void_p(index.ctypes.data)
    oc = ctypes.c_void_p(out.ctypes.data)
    lib.hamming_batch(ic, qc, oc, n, WORDS)        # warm
    best = float("inf")
    for _ in range(reps):
        t = time.perf_counter()
        lib.hamming_batch(ic, qc, oc, n, WORDS)
        best = min(best, time.perf_counter() - t)
    return best


def bench_threads(index, qc, nthreads=4, reps=7):
    n = index.shape[0]
    out = np.empty(n, dtype=np.int32)
    base, obase = index.ctypes.data, out.ctypes.data
    bounds = [(i * n // nthreads, (i + 1) * n // nthreads) for i in range(nthreads)]

    def work(a, b):
        ip = ctypes.c_void_p(base + a * SIG)
        op = ctypes.c_void_p(obase + a * 4)
        lib.hamming_batch(ip, qc, op, b - a, WORDS)

    work(0, n)                                     # warm
    best = float("inf")
    for _ in range(reps):
        ts = [threading.Thread(target=work, args=(a, b)) for a, b in bounds]
        t = time.perf_counter()
        for th in ts:
            th.start()
        for th in ts:
            th.join()
        best = min(best, time.perf_counter() - t)
    return best


def main():
    rng = np.random.default_rng(0xBEEF)
    query = np.ascontiguousarray(rng.integers(0, 256, SIG, dtype=np.uint8))
    qc = ctypes.c_void_p(query.ctypes.data)
    print(f"# TRACE on Pi Zero 2 W (aarch64, NEON) — 768-bit/96-byte, MEASURED")
    print(f"{'index N':>9} | {'1-core ms':>9} {'1-core Mp/s':>11} | "
          f"{'4-core ms':>9} {'4-core Mp/s':>11} | {'speedup':>7}")
    print("-" * 72)
    for n in (10_000, 100_000, 1_000_000):
        index = np.ascontiguousarray(rng.integers(0, 256, (n, SIG), dtype=np.uint8))
        t1 = bench_single(index, qc)
        t4 = bench_threads(index, qc, 4)
        print(f"{n:>9} | {t1*1e3:>9.2f} {n/t1/1e6:>11.1f} | "
              f"{t4*1e3:>9.2f} {n/t4/1e6:>11.1f} | {t1/t4:>6.2f}x")
        del index


if __name__ == "__main__":
    main()
