#!/usr/bin/env python3
"""TRACE coarse-search co-processor (v2) — binary Hamming top-N + live index ingest.

Two listeners over the USB-gadget link (reachable from the host at 10.55.0.1):

  QUERY  :9999   request : uint32 n_over | 96-byte query signature
                 reply   : uint32 k | k*int32 point_ids | k*int32 dists | uint32 compute_us
                 (k = min(n_over, N); ids are real Qdrant POINT ids, mapped from rows)

  INGEST :9998   request : 'TRCI' | uint32 n | uint32 sig_bytes | uint32 flags
                          | n*sig_bytes signatures | n*int32 point_ids
                 reply   : uint32 status(0=ok) | uint32 n_loaded

The resident index is hot-swapped on ingest (atomic under a lock) and persisted
to binindex_live.npy / binids_live.npy, so a restart keeps the last DB. On boot:
load the live index if present, else binindex_50k.npy (bootstrap fallback). The
host builds the compact index and pushes it here; the Pi does the Hamming search.
"""
import ctypes, os, socket, struct, threading, time
import numpy as np

WORDS = 12; SIG = WORDS * 8; QPORT = 9999; IPORT = 9998
HOME = os.path.expanduser("~/trace")
SO       = os.path.join(HOME, "native/_sricp_hamming.so")
LIVE_IDX = os.path.join(HOME, "binindex_live.npy")
LIVE_IDS = os.path.join(HOME, "binids_live.npy")
BOOT_IDX = os.environ.get("TRACE_INDEX", os.path.join(HOME, "binindex_50k.npy"))

lib = ctypes.CDLL(SO)
lib.hamming_topk.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk.restype = None

LOCK = threading.Lock()
IDX = None          # contiguous uint8 (N, 96) — kept referenced so the C ptr stays valid
IDS = None          # int32 (N,) row->point id, or None for identity
N = 0
IBASE = 0


def set_index(sigs, ids):
    global IDX, IDS, N, IBASE
    sigs = np.ascontiguousarray(sigs, dtype=np.uint8)
    idarr = None if ids is None else np.ascontiguousarray(ids, dtype=np.int32)
    with LOCK:
        IDX, IDS, N, IBASE = sigs, idarr, sigs.shape[0], sigs.ctypes.data
    print(f"[coarse] index now {sigs.shape} ({sigs.nbytes/1e6:.1f} MB), "
          f"ids={'mapped' if idarr is not None else 'identity'}, N={N}", flush=True)


def load_boot():
    if os.path.exists(LIVE_IDX):
        ids = np.load(LIVE_IDS) if os.path.exists(LIVE_IDS) else None
        print(f"[coarse] boot: live (DB-derived) index {LIVE_IDX}", flush=True)
        set_index(np.load(LIVE_IDX), ids)
    else:
        print(f"[coarse] boot: bootstrap index {BOOT_IDX} (awaiting DB onboarding)", flush=True)
        set_index(np.load(BOOT_IDX), None)


def recvall(c, n):
    b = b""
    while len(b) < n:
        p = c.recv(n - len(b))
        if not p:
            return None
        b += p
    return b


def handle_query(c):
    c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    c.settimeout(60)
    try:
        while True:
            hdr = recvall(c, 4 + SIG)
            if not hdr:
                break
            n_over = struct.unpack("<I", hdr[:4])[0]
            sig = np.frombuffer(hdr[4:4 + SIG], dtype=np.uint8)
            with LOCK:
                k = min(n_over, N)
                rids = np.empty(k, dtype=np.int32); ds = np.empty(k, dtype=np.int32)
                t = time.perf_counter()
                lib.hamming_topk(IBASE, sig.ctypes.data, N, WORDS, k, rids.ctypes.data, ds.ctypes.data)
                us = int((time.perf_counter() - t) * 1e6)
                pids = rids if IDS is None else IDS[rids]
            c.sendall(struct.pack("<I", k) + pids.astype("<i4").tobytes()
                      + ds.astype("<i4").tobytes() + struct.pack("<I", us))
    except Exception:
        pass
    finally:
        c.close()


def handle_ingest(c):
    c.settimeout(180)
    try:
        head = recvall(c, 16)
        if not head:
            return
        magic, n, sb, _flags = struct.unpack("<4sIII", head)
        if magic != b"TRCI":
            c.sendall(struct.pack("<II", 1, 0)); return
        sbuf = recvall(c, n * sb); ibuf = recvall(c, n * 4)
        if sbuf is None or ibuf is None:
            c.sendall(struct.pack("<II", 3, 0)); return
        sigs = np.frombuffer(sbuf, dtype=np.uint8).reshape(n, sb).copy()
        ids = np.frombuffer(ibuf, dtype="<i4").copy()
        set_index(sigs, ids)
        try:                                          # persist for restart durability
            np.save(LIVE_IDX, sigs); np.save(LIVE_IDS, ids)
        except Exception as e:
            print(f"[coarse] warn: persist failed: {e}", flush=True)
        c.sendall(struct.pack("<II", 0, n))
        print(f"[coarse] ingested live index: {n} points from host", flush=True)
    except Exception as e:
        try:
            c.sendall(struct.pack("<II", 2, 0))
        except Exception:
            pass
        print(f"[coarse] ingest error: {e}", flush=True)
    finally:
        c.close()


def serve(port, handler):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", port)); s.listen(16)
    while True:
        c, _ = s.accept()
        threading.Thread(target=handler, args=(c,), daemon=True).start()


if __name__ == "__main__":
    load_boot()
    print(f"[coarse] listening query :{QPORT}  ingest :{IPORT}", flush=True)
    threading.Thread(target=serve, args=(IPORT, handle_ingest), daemon=True).start()
    serve(QPORT, handle_query)
