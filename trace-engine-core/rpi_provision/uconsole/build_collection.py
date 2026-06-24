#!/usr/bin/env python3
"""Build the uConsole's Qdrant 'main DB' — the deterministic 50K demo collection.

Creates the collection (768-d, Cosine, default HNSW) and upserts the corpus with
point id = row index, so the Pi's DB-derived index lines up by construction.
Raw HTTP (urllib) — needs only numpy. Idempotent: skips if already populated.

  QDRANT_URL  default http://localhost:6333
  COLLECTION  default trace_bench
  LIMIT       optional cap on points (testing)
"""
import json, os, sys, time, urllib.request
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "/opt/trace/uconsole")
import qdrant_corpus as qc

URL   = os.environ.get("QDRANT_URL", "http://localhost:6333").rstrip("/")
COLL  = os.environ.get("COLLECTION", "trace_bench")
LIMIT = int(os.environ.get("LIMIT", "0"))
BATCH = int(os.environ.get("BATCH", "1000"))


def req(method, path, body=None, t=60):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(URL + path, data=data, method=method,
                               headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=t) as resp:
        return json.load(resp)


def count():
    try:
        return req("GET", f"/collections/{COLL}")["result"]["points_count"]
    except Exception:
        return None


def main():
    have = count()
    X, _ = qc.gen()
    n = LIMIT if LIMIT else X.shape[0]
    if have and have >= n:
        print(f"[db] '{COLL}' already has {have} points — nothing to do.", flush=True); return
    dim = X.shape[1]
    print(f"[db] creating '{COLL}' ({dim}-d, Cosine) and upserting {n} points...", flush=True)
    # (re)create collection
    try:
        req("DELETE", f"/collections/{COLL}")
    except Exception:
        pass
    req("PUT", f"/collections/{COLL}",
        {"vectors": {"size": dim, "distance": "Cosine"},
         "hnsw_config": {"m": 16, "ef_construct": 100}})
    t0 = time.time()
    for i in range(0, n, BATCH):
        e = min(i + BATCH, n)
        pts = [{"id": int(j), "vector": X[j].tolist()} for j in range(i, e)]
        req("PUT", f"/collections/{COLL}/points?wait=true", {"points": pts})
        print(f"\r[db] upserted {e}/{n}", end="", flush=True)
    print(f"\n[db] done in {time.time()-t0:.1f}s — '{COLL}' has {count()} points.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[db] FAILED: {e}", file=sys.stderr); sys.exit(1)
