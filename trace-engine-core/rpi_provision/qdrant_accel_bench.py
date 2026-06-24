"""Three honest 'does the Pi accelerate search?' benchmarks (Pi coarse over USB).
  1. Pi vs host brute-force EXACT float  (full host)
  2. Concurrent throughput: host-only (Qdrant HNSW) vs host+Pi split
  3. Constrained host: host exact pinned to 1 thread (weak-CPU emulation) vs Pi
Pi compute is fixed (its own silicon) so it doesn't change when the host is throttled.
"""
import socket, struct, time, threading, statistics, sys
import numpy as np
from qdrant_client import QdrantClient
import qdrant_corpus as qc

K = qc.K; COLL = "trace_bench"; QURL = "http://localhost:6333"; PI = ("10.55.0.1", 9999)
print("loading corpus + ground truth …", flush=True)
X, Q = qc.gen(); GT = qc.ground_truth(X, Q)
Qs = np.ascontiguousarray(np.packbits((Q > 0).astype(np.uint8), axis=1, bitorder="little"))
N, DIM = X.shape; NQ = len(Q)


def new_pi():
    s = socket.socket(); s.settimeout(20); s.connect(PI); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1); return s


def pi_coarse(s, qsig, n):
    s.sendall(struct.pack("<I", n) + qsig)
    need = 4 + n*8 + 4; chunks = []; got = 0
    while got < need:
        c = s.recv(need - got); chunks.append(c); got += len(c)
    buf = b"".join(chunks)
    return np.frombuffer(buf[4:4 + n*4], dtype="<i4"), struct.unpack("<I", buf[-4:])[0] / 1000


def rec(found, gt): return len(set(int(i) for i in found) & gt) / len(gt)
def exact(qf): sims = X @ qf; return np.argpartition(-sims, K)[:K]
def pi_search(s, qi, n): cand, c = pi_coarse(s, Qs[qi].tobytes(), n); return cand[np.argpartition(-(X[cand] @ Q[qi]), K)[:K]], c

NOVER = 1000

# ── Bench 1 ──────────────────────────────────────────────────────────────────
print(f"\n=== BENCH 1: Pi coarse+rerank (n={NOVER}, over USB) vs host brute-force EXACT (full {'?'} threads) ===")
s = new_pi(); exact(Q[0]); pi_search(s, 0, NOVER)
ex, pl, pr, pc = [], [], [], []
for qi in range(NQ):
    t = time.perf_counter(); exact(Q[qi]); ex.append((time.perf_counter()-t)*1000)
    t = time.perf_counter(); top, c = pi_search(s, qi, NOVER); pl.append((time.perf_counter()-t)*1000); pr.append(rec(top, GT[qi])); pc.append(c)
print(f"  host exact float : p50 {statistics.median(ex):6.2f} ms   recall 1.00 (this IS ground truth)")
print(f"  Pi coarse+rerank : p50 {statistics.median(pl):6.2f} ms   recall {np.mean(pr):.3f}   (Pi compute p50 {statistics.median(pc):.2f} ms @ ~2 W)")
s.close()

# ── Bench 2 ──────────────────────────────────────────────────────────────────
print("\n=== BENCH 2: concurrent throughput (4 s) — host-only Qdrant vs host+Pi split ===")
def qdrant_worker(stop, cnt, idx):
    try:
        cl = QdrantClient(url=QURL, timeout=10); i = idx
        while not stop.is_set():
            cl.query_points(COLL, query=Q[i % NQ].tolist(), limit=K); i += 7; cnt[0] += 1
    except Exception: pass
def pi_worker(stop, cnt, idx):
    try:
        s = new_pi(); i = idx
        while not stop.is_set():
            pi_search(s, i % NQ, NOVER); i += 7; cnt[0] += 1
        s.close()
    except Exception: pass
def run_pool(workers, dur=4.0):
    stop = threading.Event(); counts = [[0] for _ in workers]
    ths = [threading.Thread(target=w, args=(stop, counts[i], i*11), daemon=True) for i, w in enumerate(workers)]
    [t.start() for t in ths]; time.sleep(dur); stop.set(); [t.join(3) for t in ths]   # bounded join — never hang
    return sum(c[0] for c in counts) / dur
qps_host = run_pool([qdrant_worker]*6)
qps_mix = run_pool([qdrant_worker]*6 + [pi_worker]*1)
print(f"  host-only (6× Qdrant HNSW)        : {qps_host:6.0f} q/s")
print(f"  host+Pi   (6× Qdrant + 1× Pi/USB) : {qps_mix:6.0f} q/s   ->  +{qps_mix-qps_host:.0f} q/s from the Pi ({qps_mix/qps_host:.2f}×)")

# ── Bench 3 ──────────────────────────────────────────────────────────────────
print("\n=== BENCH 3: CONSTRAINED host — exact float pinned to 1 thread (weak-CPU emulation) vs Pi ===")
try:
    from threadpoolctl import threadpool_limits
    s = new_pi()
    with threadpool_limits(limits=1):
        exact(Q[0])
        ex1, pl1 = [], []
        for qi in range(NQ):
            t = time.perf_counter(); exact(Q[qi]); ex1.append((time.perf_counter()-t)*1000)
            t = time.perf_counter(); pi_search(s, qi, NOVER); pl1.append((time.perf_counter()-t)*1000)
    s.close()
    sp = statistics.median(ex1)/statistics.median(pl1)
    print(f"  host exact (1 thread): p50 {statistics.median(ex1):6.2f} ms")
    print(f"  Pi coarse+rerank     : p50 {statistics.median(pl1):6.2f} ms   ->  Pi is {sp:.2f}× {'FASTER' if sp>1 else 'slower'} on a constrained host")
except ImportError:
    print("  (threadpoolctl not installed — skipping; pip install threadpoolctl)")
