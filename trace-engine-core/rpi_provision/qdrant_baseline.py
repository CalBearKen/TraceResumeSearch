"""Stage 1 — load the corpus into Qdrant (standard HNSW) and benchmark the baseline."""
import time
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
import qdrant_corpus as qc

URL = "http://host.docker.internal:6333"
COLL = "trace_bench"

X, Q = qc.gen()
N, DIM = X.shape
print(f"corpus {N}x{DIM}  queries {len(Q)}  k={qc.K}", flush=True)

print("ground truth (exact cosine)…", flush=True)
t = time.time(); GT = qc.ground_truth(X, Q); print(f"  {time.time()-t:.1f}s", flush=True)

client = QdrantClient(url=URL, timeout=180)
try:
    client.delete_collection(COLL)
except Exception:
    pass
client.create_collection(COLL, vectors_config=VectorParams(size=DIM, distance=Distance.COSINE))

print("upserting…", flush=True)
t = time.time()
B = 1000
for i in range(0, N, B):
    pts = [PointStruct(id=int(j), vector=X[j].tolist()) for j in range(i, min(i + B, N))]
    client.upsert(COLL, points=pts, wait=False)


def wait_green(timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        info = client.get_collection(COLL)
        st = getattr(info.status, "value", str(info.status))
        if (info.points_count or 0) >= N and st == "green":
            return info
        time.sleep(2)
    return client.get_collection(COLL)


info = wait_green()
print(f"  loaded {info.points_count} pts in {time.time()-t:.1f}s  status={getattr(info.status,'value',info.status)}", flush=True)


def recall(found, gtset):
    return len(set(found) & gtset) / len(gtset)


client.query_points(COLL, query=Q[0].tolist(), limit=qc.K)        # warm
lat, rec = [], []
for qi in range(len(Q)):
    t = time.perf_counter()
    res = client.query_points(COLL, query=Q[qi].tolist(), limit=qc.K).points
    lat.append(time.perf_counter() - t)
    rec.append(recall([p.id for p in res], GT[qi]))
lat = np.array(lat) * 1e3
print(f"\n=== BASELINE: Qdrant HNSW (float32, cosine, standard config) ===")
print(f"  recall@{qc.K} = {np.mean(rec):.3f}")
print(f"  latency: p50={np.percentile(lat,50):.2f} ms  p95={np.percentile(lat,95):.2f} ms  mean={lat.mean():.2f} ms")
print(f"  throughput (sequential): {1000/lat.mean():.0f} q/s")
