#!/usr/bin/env python3
"""TRACE co-processor onboarding — build the binary index FROM the host DB.

This is what makes the Pi a real co-processor: on plug-in it scrolls the
uConsole's Qdrant collection (the "main DB") over the USB link, sign-quantizes
every vector into a 96-byte signature, and writes a resident binary index
(~4.8 MB for 50K) plus the point-id map. The index is derived from the live
database, not a parallel copy — so IDs are correct by construction.

Stdlib + numpy only (no qdrant-client needed on the Pi).

  QDRANT_URL  default http://10.55.0.2:6333   (the uConsole, over USB)
  COLLECTION  default trace_bench
Writes:
  ~/trace/binindex_live.npy  (N x 96 uint8)  — the resident signatures
  ~/trace/binids_live.npy    (N int32)       — row -> Qdrant point id
"""
import gc, json, os, sys, time, urllib.request
import numpy as np

URL  = os.environ.get("QDRANT_URL", "http://10.55.0.2:6333").rstrip("/")
COLL = os.environ.get("COLLECTION", "trace_bench")
OUT_IDX = os.path.expanduser(os.environ.get("TRACE_LIVE_INDEX", "~/trace/binindex_live.npy"))
OUT_IDS = os.path.expanduser(os.environ.get("TRACE_LIVE_IDS",   "~/trace/binids_live.npy"))
# Small pages: a page of N points pulls N*768 floats as Python objects, which on
# the 416 MB Pi Zero spikes memory hard. 512 keeps the transient ~10 MB; the
# resident index stays ~4.8 MB. The vectors are packed and discarded per page.
PAGE = int(os.environ.get("PAGE", "512"))


def _post(path, body, timeout=30):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _get(path, timeout=15):
    with urllib.request.urlopen(URL + path, timeout=timeout) as r:
        return json.load(r)


def build():
    info = _get(f"/collections/{COLL}")["result"]
    n = info["points_count"]
    dim = info["config"]["params"]["vectors"]["size"]
    nbytes = dim // 8
    if dim != 768:
        print(f"[onboard] WARNING dim={dim}; coarse server expects 768-bit/96-byte", flush=True)
    print(f"[onboard] {URL}/{COLL}: {n} points x {dim}d -> {nbytes}-byte sigs (~{n*nbytes/1e6:.1f} MB)", flush=True)

    sigs = np.empty((n, nbytes), dtype=np.uint8)
    ids  = np.empty(n, dtype=np.int64)
    got = 0; offset = None; t0 = time.time()
    while True:
        body = {"limit": PAGE, "with_payload": False, "with_vector": True}
        if offset is not None:
            body["offset"] = offset
        res = _post(f"/collections/{COLL}/points/scroll", body)["result"]
        pts = res.get("points", [])
        if not pts:
            break
        for p in pts:
            if got >= n:                       # collection grew mid-scroll; grow arrays
                sigs = np.vstack([sigs, np.empty((PAGE, nbytes), np.uint8)])
                ids  = np.concatenate([ids, np.empty(PAGE, np.int64)])
                n = sigs.shape[0]
            v = np.asarray(p["vector"], dtype=np.float32)
            sigs[got] = np.packbits((v > 0).astype(np.uint8), bitorder="little")
            ids[got]  = int(p["id"])
            got += 1
        print(f"\r[onboard] {got} points", end="", flush=True)
        offset = res.get("next_page_offset")
        if offset is None:
            break
    sigs = np.ascontiguousarray(sigs[:got]); ids = ids[:got]
    print(f"\n[onboard] built {got} signatures in {time.time()-t0:.1f}s", flush=True)

    np.save(OUT_IDX, sigs)
    np.save(OUT_IDS, ids.astype(np.int32))
    print(f"[onboard] wrote {OUT_IDX} ({sigs.nbytes/1e6:.1f} MB) + {OUT_IDS} ({got} ids)", flush=True)
    return got


if __name__ == "__main__":
    try:
        build()
    except Exception as e:
        print(f"[onboard] FAILED: {e}", file=sys.stderr)
        sys.exit(1)
