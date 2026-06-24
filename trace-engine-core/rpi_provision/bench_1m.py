#!/usr/bin/env python3
"""1M-scale: host exact float O(N) scan vs Pi binary coarse over USB — the latency crossover.

  python bench_1m.py --genindex <path>   # generate corpus, save the 96-byte binary index, exit
  python bench_1m.py                      # regen corpus + queries + GT, run bench 1 (full) + 3 (1-thread)
Deterministic (same seed) so the host's float X and the Pi's binary index are the same vectors.
"""
import os, socket, struct, sys, time, statistics
import numpy as np

SEED = 20260616; N = 1_000_000; DIM = 768; NC = 200; NQ = 100; K = 10
PI = ("10.55.0.1", 9999); NOVER = 2000; BLK = 100_000


def gen_X():
    rng = np.random.default_rng(SEED)
    centers = rng.standard_normal((NC, DIM)).astype(np.float32); centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    assign = rng.integers(0, NC, N)
    X = np.empty((N, DIM), dtype=np.float32)
    for i in range(0, N, BLK):
        e = min(i + BLK, N)
        blk = centers[assign[i:e]] + 0.18 * rng.standard_normal((e - i, DIM)).astype(np.float32)
        blk /= np.linalg.norm(blk, axis=1, keepdims=True); X[i:e] = blk
    qi = np.random.default_rng(SEED + 1).integers(0, N, NQ)
    Q = X[qi] + 0.10 * np.random.default_rng(SEED + 2).standard_normal((NQ, DIM)).astype(np.float32)
    Q /= np.linalg.norm(Q, axis=1, keepdims=True)
    return X, np.ascontiguousarray(Q.astype(np.float32))


def sign_pack(M):
    out = np.empty((M.shape[0], DIM // 8), dtype=np.uint8)
    for i in range(0, M.shape[0], BLK):
        e = min(i + BLK, M.shape[0]); out[i:e] = np.packbits((M[i:e] > 0).astype(np.uint8), axis=1, bitorder="little")
    return out


if len(sys.argv) > 2 and sys.argv[1] == "--genindex":
    print(f"generating {N}×{DIM} corpus + binary index …", flush=True)
    X, _ = gen_X(); bi = sign_pack(X)
    np.save(sys.argv[2], bi)
    print(f"saved {sys.argv[2]}: {bi.shape} {bi.nbytes/1e6:.0f} MB", flush=True)
    sys.exit(0)


def new_pi():
    s = socket.socket(); s.settimeout(30); s.connect(PI); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); return s


def pi_coarse(s, qsig, n):
    s.sendall(struct.pack("<I", n) + qsig)
    need = 4 + n*8 + 4; chunks = []; got = 0
    while got < need:
        c = s.recv(need - got)
        if not c: break
        chunks.append(c); got += len(c)
    buf = b"".join(chunks)
    return np.frombuffer(buf[4:4 + n*4], dtype="<i4"), struct.unpack("<I", buf[-4:])[0] / 1000


def rec(found, gt): return len(set(int(i) for i in found) & gt) / K


print(f"regenerating {N}×{DIM} corpus (deterministic, ~{N*DIM*4//10**9:.0f} GB) …", flush=True)
X, Q = gen_X(); Qs = sign_pack(Q)
print("running bench 1 (full host) — host exact also serves as ground truth …", flush=True)
s = new_pi(); _ = X @ Q[0]; pi_coarse(s, Qs[0].tobytes(), NOVER)
ex, GT, pl, pr, pc = [], [], [], [], []
for qi in range(NQ):
    t = time.perf_counter(); top = np.argpartition(-(X @ Q[qi]), K)[:K]; ex.append((time.perf_counter()-t)*1000); GT.append(set(int(j) for j in top))
    t = time.perf_counter(); cand, comp = pi_coarse(s, Qs[qi].tobytes(), NOVER); rr = cand[np.argpartition(-(X[cand] @ Q[qi]), K)[:K]]
    pl.append((time.perf_counter()-t)*1000); pr.append(rec(rr, GT[qi])); pc.append(comp)
spd = statistics.median(ex)/statistics.median(pl)
print(f"\n=== BENCH 1 @ N={N:,} (FULL host) ===")
print(f"  host exact float : p50 {statistics.median(ex):6.1f} ms   recall 1.00")
print(f"  Pi coarse+rerank : p50 {statistics.median(pl):6.1f} ms   recall {np.mean(pr):.3f}   (Pi compute {statistics.median(pc):.1f} ms @ ~2 W)")
print(f"  -> Pi is {spd:.2f}x {'FASTER' if spd>=1 else 'slower'}")
s.close()

try:
    from threadpoolctl import threadpool_limits
    s = new_pi()
    with threadpool_limits(limits=1):
        _ = X @ Q[0]; ex1, pl1 = [], []
        for qi in range(NQ):
            t = time.perf_counter(); _ = np.argpartition(-(X @ Q[qi]), K)[:K]; ex1.append((time.perf_counter()-t)*1000)
            t = time.perf_counter(); cand, _ = pi_coarse(s, Qs[qi].tobytes(), NOVER); _ = cand[np.argpartition(-(X[cand] @ Q[qi]), K)[:K]]; pl1.append((time.perf_counter()-t)*1000)
    s.close()
    spd = statistics.median(ex1)/statistics.median(pl1)
    print(f"\n=== BENCH 3 @ N={N:,} (host pinned to 1 thread = weak-CPU emulation) ===")
    print(f"  host exact (1 thread): p50 {statistics.median(ex1):6.1f} ms")
    print(f"  Pi coarse+rerank     : p50 {statistics.median(pl1):6.1f} ms   -> Pi is {spd:.2f}x {'FASTER' if spd>=1 else 'slower'}")
except ImportError:
    pass
