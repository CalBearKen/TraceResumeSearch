#!/usr/bin/env python3
"""Interactive TRACE-vs-Qdrant search demo (TRACE coarse runs on the Pi over USB).

For each query, shows side-by-side metrics:
  - Qdrant HNSW (float, over HTTP)   vs
  - TRACE binary coarse on the Pi (over the USB link) -> float rerank on the host.

Run (host):
  python qdrant_demo_cli.py            # interactive
  python qdrant_demo_cli.py --bench    # aggregate over all queries (non-interactive)
Needs: qdrant-client, numpy.  Qdrant at localhost:6333, Pi coarse server at 10.55.0.1:9999.
"""
import os, random, socket, statistics, struct, sys, time
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
import numpy as np
from qdrant_client import QdrantClient
import qdrant_corpus as qc

QDRANT_URL = "http://localhost:6333"
PI_ADDR = (os.environ.get("PI_HOST", "10.55.0.1"), 9999)
COLL = "trace_bench"
K = qc.K
C = {"g":"\033[32m","c":"\033[36m","y":"\033[33m","d":"\033[90m","b":"\033[1m","r":"\033[0m","R":"\033[31m"}

print("loading corpus + ground truth …", flush=True)
X, Q = qc.gen()
GT = qc.ground_truth(X, Q)
Qs = np.ascontiguousarray(np.packbits((Q > 0).astype(np.uint8), axis=1, bitorder="little"))
client = QdrantClient(url=QDRANT_URL, timeout=30)
pi = socket.socket(); pi.connect(PI_ADDR); pi.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)


def pi_coarse(qsig, n_over):
    t = time.perf_counter()
    pi.sendall(struct.pack("<I", n_over) + qsig)
    need = 4 + n_over*4 + n_over*4 + 4; buf = b""
    while len(buf) < need: buf += pi.recv(need - len(buf))
    rtt = (time.perf_counter() - t) * 1000
    ids = np.frombuffer(buf[4:4 + n_over*4], dtype="<i4")
    return ids, rtt, struct.unpack("<I", buf[-4:])[0] / 1000


def recall(found, gt):
    return len(set(int(i) for i in found) & gt) / len(gt)


def run_query(qi, n_over):
    qf, gt = Q[qi], GT[qi]
    t = time.perf_counter()
    res = client.query_points(COLL, query=qf.tolist(), limit=K).points
    q_lat = (time.perf_counter() - t) * 1000
    q_ids = [p.id for p in res]
    cand, usb_rtt, pi_comp = pi_coarse(Qs[qi].tobytes(), n_over)
    t = time.perf_counter()
    sims = X[cand] @ qf
    top = cand[np.argpartition(-sims, K)[:K]]
    rerank = (time.perf_counter() - t) * 1000
    t_ids = top.tolist()
    return dict(q_lat=q_lat, q_rec=recall(q_ids, gt), q_ids=q_ids, usb_rtt=usb_rtt, pi_comp=pi_comp,
                rerank=rerank, t_total=usb_rtt + rerank, t_rec=recall(t_ids, gt), t_ids=t_ids,
                overlap=len(set(q_ids) & set(int(i) for i in t_ids)), n_over=n_over)


def bar(ms, mx=20, w=22):
    n = max(0, min(w, round(ms / mx * w))); return "█" * n + "·" * (w - n)


def show(qi, m):
    print(f"\n{C['b']}── query #{qi}  (oversample n={m['n_over']}) ─────────────────────────{C['r']}")
    print(f"  {C['c']}Qdrant HNSW{C['r']}  {m['q_lat']:6.2f} ms  {C['c']}{bar(m['q_lat'])}{C['r']}  recall@{K} {m['q_rec']:.2f}")
    print(f"  {C['g']}TRACE·USB  {C['r']}  {m['t_total']:6.2f} ms  {C['g']}{bar(m['t_total'])}{C['r']}  recall@{K} {m['t_rec']:.2f}")
    print(f"  {C['d']}             coarse(Pi): wire {m['usb_rtt']-m['pi_comp']:.2f} + compute {m['pi_comp']:.2f} ms  |  rerank {m['rerank']:.2f} ms{C['r']}")
    spd = m['q_lat'] / m['t_total'] if m['t_total'] else 0
    col = C['g'] if spd >= 1 else C['R']
    print(f"  result overlap {C['y']}{m['overlap']}/{K}{C['r']}   ·   TRACE/USB is {col}{spd:.2f}× {'faster' if spd>=1 else 'slower'}{C['r']} than Qdrant")


if "--bench" in sys.argv:
    n_over = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 200
    for qi in range(5): run_query(qi, n_over)             # warm
    ms = [run_query(qi, n_over) for qi in range(len(Q))]
    print(f"\n=== {len(Q)} queries · oversample n={n_over} · TRACE coarse over USB ===")
    print(f"  {C['c']}Qdrant HNSW{C['r']} : p50 {statistics.median(x['q_lat'] for x in ms):5.2f} ms   recall@{K} {np.mean([x['q_rec'] for x in ms]):.3f}")
    print(f"  {C['g']}TRACE·USB  {C['r']} : p50 {statistics.median(x['t_total'] for x in ms):5.2f} ms   recall@{K} {np.mean([x['t_rec'] for x in ms]):.3f}")
    print(f"  {C['d']}  Pi compute p50 {statistics.median(x['pi_comp'] for x in ms):.2f} ms | USB wire p50 {statistics.median(x['usb_rtt']-x['pi_comp'] for x in ms):.2f} ms | rerank p50 {statistics.median(x['rerank'] for x in ms):.2f} ms{C['r']}")
    print(f"  mean result overlap {np.mean([x['overlap'] for x in ms]):.1f}/{K}")
else:
    print(f"\n{C['b']}TRACE vs Qdrant — live (TRACE coarse on the Pi over USB){C['r']}")
    print("Enter=next · <number>=query# · r=random · 'n <N>'=set oversample · q=quit")
    qi, n_over = 0, 200
    while True:
        try: cmd = input(f"\n{C['d']}[q#{qi} n={n_over}]{C['r']} > ").strip()
        except (EOFError, KeyboardInterrupt): break
        if cmd == "q": break
        if cmd == "r": qi = random.randrange(len(Q))
        elif cmd.startswith("n "): n_over = max(K, int(cmd.split()[1])); continue
        elif cmd.isdigit(): qi = int(cmd) % len(Q)
        else: qi = (qi + 1) % len(Q)
        show(qi, run_query(qi, n_over))
