#!/usr/bin/env python3
"""Confirm the Pi Zero 2 W Hamming scan is memory-bandwidth-bound, and measure
full single-query search latency (kernel + top-k).

A) 1->4 thread sweep on a 1M index: if GB/s plateaus, it's bandwidth.
B) cache-resident control: each thread hammers its OWN ~24KB (L1-resident) buffer.
   If 4-thread aggregate ~= 4x 1-thread, threading parallelizes fine -> proving the
   large-index non-scaling is memory bandwidth, not a threading artifact.
C) full search latency: hamming_batch + np.argpartition top-10, single core.
"""
import ctypes, os, time, threading
import numpy as np

WORDS = 12; SIG = WORDS * 8
lib = ctypes.CDLL(os.path.expanduser("~/trace/native/_sricp_hamming.so"))
lib.hamming_batch.argtypes = [ctypes.c_void_p] * 3 + [ctypes.c_int] * 2
lib.hamming_batch.restype = None
rng = np.random.default_rng(0xBEEF)
query = np.ascontiguousarray(rng.integers(0, 256, SIG, dtype=np.uint8))
qc = ctypes.c_void_p(query.ctypes.data)


def scan_threads(index, nthreads, reps=7):
    n = index.shape[0]; out = np.empty(n, dtype=np.int32)
    base, obase = index.ctypes.data, out.ctypes.data
    bnd = [(i * n // nthreads, (i + 1) * n // nthreads) for i in range(nthreads)]
    def work(a, b):
        lib.hamming_batch(ctypes.c_void_p(base + a * SIG), qc,
                          ctypes.c_void_p(obase + a * 4), b - a, WORDS)
    work(0, n)
    best = float("inf")
    for _ in range(reps):
        ts = [threading.Thread(target=work, args=(a, b)) for a, b in bnd]
        t = time.perf_counter()
        for th in ts: th.start()
        for th in ts: th.join()
        best = min(best, time.perf_counter() - t)
    return best


print("== A) bandwidth scaling on a 1,000,000-row index ==")
idx = np.ascontiguousarray(rng.integers(0, 256, (1_000_000, SIG), dtype=np.uint8))
nb = idx.nbytes
for nt in (1, 2, 3, 4):
    t = scan_threads(idx, nt)
    print(f"   {nt} thread(s): {t*1e3:6.1f} ms   {1e6/t/1e6:5.1f} Mp/s   {nb/t/1e9:4.2f} GB/s")
del idx

print("== B) cache-resident control (each thread hammers own ~24KB L1 buffer) ==")
SMALL = 256                       # 256*96B = 24KB -> L1-resident
def hammer(buf, reps):
    n = buf.shape[0]; out = np.empty(n, dtype=np.int32)
    bc = ctypes.c_void_p(buf.ctypes.data); oc = ctypes.c_void_p(out.ctypes.data)
    for _ in range(reps):
        lib.hamming_batch(bc, qc, oc, n, WORDS)
def control(nthreads, iters=30000):
    bufs = [np.ascontiguousarray(rng.integers(0, 256, (SMALL, SIG), dtype=np.uint8))
            for _ in range(nthreads)]
    hammer(bufs[0], 100)          # warm
    ts = [threading.Thread(target=hammer, args=(bufs[i], iters)) for i in range(nthreads)]
    t = time.perf_counter()
    for th in ts: th.start()
    for th in ts: th.join()
    dt = time.perf_counter() - t
    return nthreads * iters * SMALL / dt / 1e6
r1 = control(1); r4 = control(4)
print(f"   1 thread : {r1:6.1f} Mp/s aggregate")
print(f"   4 threads: {r4:6.1f} Mp/s aggregate   -> {r4/r1:.2f}x scaling (cache-resident)")

print("== C) full single-query search latency (kernel + argpartition top-10), 1-core ==")
for n in (10_000, 100_000, 1_000_000):
    index = np.ascontiguousarray(rng.integers(0, 256, (n, SIG), dtype=np.uint8))
    out = np.empty(n, dtype=np.int32)
    ic = ctypes.c_void_p(index.ctypes.data); oc = ctypes.c_void_p(out.ctypes.data)
    lib.hamming_batch(ic, qc, oc, n, WORDS); _ = np.argpartition(out, 10)[:10]
    best = float("inf")
    for _ in range(7):
        t = time.perf_counter()
        lib.hamming_batch(ic, qc, oc, n, WORDS)
        _ = np.argpartition(out, 10)[:10]
        best = min(best, time.perf_counter() - t)
    print(f"   N={n:>9}: {best*1e3:7.2f} ms  (full search, top-10)")
    del index
