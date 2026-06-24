"""Stage 2 — boost: TRACE binary coarse top-N -> exact float rerank, in-process (host x86)."""
import time, ctypes
import numpy as np
import qdrant_corpus as qc

WORDS = 12                                   # 768-d -> 96-byte signatures
lib = ctypes.CDLL("/work/native/_sricp_hamming.so")
lib.hamming_topk.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk.restype = None

X, Q = qc.gen()
N, DIM = X.shape
GT = qc.ground_truth(X, Q)


def sign_pack(M):
    return np.packbits((M > 0).astype(np.uint8), axis=1, bitorder="little")


idx = np.ascontiguousarray(sign_pack(X))     # uint8[N,96]
Qs = np.ascontiguousarray(sign_pack(Q))      # uint8[nq,96]
ibase = idx.ctypes.data


def two_stage(qf, qsig_ptr, n_over):
    ids = np.empty(n_over, dtype=np.int32); ds = np.empty(n_over, dtype=np.int32)
    lib.hamming_topk(ibase, qsig_ptr, N, WORDS, n_over, ids.ctypes.data, ds.ctypes.data)
    sims = X[ids] @ qf                         # exact cosine rerank of candidates
    return ids[np.argpartition(-sims, qc.K)[:qc.K]]


print(f"corpus {N}x{DIM}, 96-byte signatures ({idx.nbytes/1e6:.1f} MB index)")
print(f"{'coarse N':>9} {'recall@10':>10} {'p50 ms':>8} {'mean ms':>8} {'q/s':>7}")
for n_over in (50, 100, 200, 500, 1000):
    two_stage(Q[0], Qs[0].ctypes.data, n_over)   # warm
    lat, rec = [], []
    for qi in range(len(Q)):
        t = time.perf_counter()
        top = two_stage(Q[qi], Qs[qi].ctypes.data, n_over)
        lat.append(time.perf_counter() - t)
        rec.append(len(set(int(j) for j in top) & GT[qi]) / qc.K)
    lat = np.array(lat) * 1e3
    print(f"{n_over:>9} {np.mean(rec):>10.3f} {np.percentile(lat,50):>8.2f} {lat.mean():>8.2f} {1000/lat.mean():>7.0f}")
