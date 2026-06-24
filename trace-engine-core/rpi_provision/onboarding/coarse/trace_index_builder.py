#!/usr/bin/env python3
"""TRACE index builder — derive the co-processor's binary index from the host DB.

Scrolls a Qdrant collection (the "main DB"), sign-quantizes every vector into a
96-byte signature, and PUSHES the compact index (~4.8 MB for 50K) + point-id map
to the Pi's coarse-server ingest port. The Pi hot-swaps it and serves Hamming
search returning real point IDs.

The host-vs-Pi "where do we build the index" toggle is simply WHERE this script
runs (the CLI setup wizard picks it; default = host):

  • Host build (default):  on the uConsole — QDRANT_URL=http://localhost:6333,
                           INGEST_HOST=10.55.0.1     (push to the Pi over USB)
  • Pi build (option):     on the Pi          — QDRANT_URL=http://10.55.0.2:6333,
                           INGEST_HOST=127.0.0.1     (slower, memory-lean paging)

Stdlib + numpy only (no qdrant-client needed).
"""
import gc, json, os, socket, struct, sys, time, urllib.request
import numpy as np

URL   = os.environ.get("QDRANT_URL", "http://localhost:6333").rstrip("/")
COLL  = os.environ.get("COLLECTION", "trace_bench")
IHOST = os.environ.get("INGEST_HOST", "10.55.0.1")
IPORT = int(os.environ.get("INGEST_PORT", "9998"))
# Small pages bound the transient float memory (matters when this runs on the Pi).
PAGE  = int(os.environ.get("PAGE", "2000"))
SAVE  = os.environ.get("SAVE_NPY", "")            # optional local .npy path prefix


def _post(path, body, timeout=30):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _get(path, timeout=15):
    with urllib.request.urlopen(URL + path, timeout=timeout) as r:
        return json.load(r)


def build_signatures():
    info = _get(f"/collections/{COLL}")["result"]
    n = info["points_count"]
    dim = info["config"]["params"]["vectors"]["size"]
    nbytes = dim // 8
    if dim != 768:
        print(f"[build] WARNING dim={dim}; coarse server expects 768-bit/96-byte", flush=True)
    print(f"[build] {URL}/{COLL}: {n} points x {dim}d -> {nbytes}-byte sigs (~{n*nbytes/1e6:.1f} MB)", flush=True)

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
            if got >= sigs.shape[0]:                # collection grew mid-scroll
                sigs = np.vstack([sigs, np.empty((PAGE, nbytes), np.uint8)])
                ids = np.concatenate([ids, np.empty(PAGE, np.int64)])
            v = np.asarray(p["vector"], dtype=np.float32)
            sigs[got] = np.packbits((v > 0).astype(np.uint8), bitorder="little")
            ids[got] = int(p["id"]); got += 1
        offset = res.get("next_page_offset")
        print(f"\r[build] {got} points", end="", flush=True)
        del res, pts; gc.collect()
        if offset is None:
            break
    print(f"\n[build] {got} signatures in {time.time()-t0:.1f}s", flush=True)
    return np.ascontiguousarray(sigs[:got]), ids[:got].astype(np.int32)


def _recvall(s, n):
    b = b""
    while len(b) < n:
        p = s.recv(n - len(b))
        if not p:
            return None
        b += p
    return b


def push(sigs, ids):
    n, sb = sigs.shape
    print(f"[build] pushing {n} sigs ({sigs.nbytes/1e6:.1f} MB) -> {IHOST}:{IPORT}", flush=True)
    s = socket.create_connection((IHOST, IPORT), timeout=60)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.sendall(b"TRCI" + struct.pack("<III", n, sb, 0))
    s.sendall(np.ascontiguousarray(sigs, np.uint8).tobytes())
    s.sendall(np.ascontiguousarray(ids, "<i4").tobytes())
    status, n_loaded = struct.unpack("<II", _recvall(s, 8)); s.close()
    if status != 0:
        raise RuntimeError(f"ingest rejected (status {status})")
    print(f"[build] co-processor loaded {n_loaded} points OK", flush=True)


def main():
    sigs, ids = build_signatures()
    if SAVE:
        np.save(SAVE + "binindex_live.npy", sigs); np.save(SAVE + "binids_live.npy", ids)
        print(f"[build] saved {SAVE}binindex_live.npy", flush=True)
    push(sigs, ids)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[build] FAILED: {e}", file=sys.stderr); sys.exit(1)
