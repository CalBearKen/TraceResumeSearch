"""Stage 3 (Pi) — coarse Hamming top-N over the resident binary index (the co-processor work).
Pi holds only the 4.8 MB binary index; rerank stays on the host."""
import ctypes, os, time
import numpy as np

WORDS = 12
lib = ctypes.CDLL(os.path.expanduser("~/trace/native/_sricp_hamming.so"))
lib.hamming_topk.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.hamming_topk.restype = None

idx = np.ascontiguousarray(np.load(os.path.expanduser("~/trace/binindex.npy")))
Qs = np.ascontiguousarray(np.load(os.path.expanduser("~/trace/qsigs.npy")))
N = idx.shape[0]; ibase = idx.ctypes.data
print(f"Pi coarse tier: index {idx.shape} ({idx.nbytes/1e6:.1f} MB resident), {len(Qs)} queries, single core")
print(f"{'coarse N':>9} {'per-query ms':>13} {'q/s':>8}")
for n_over in (50, 100, 200, 500, 1000):
    ids = np.empty(n_over, dtype=np.int32); ds = np.empty(n_over, dtype=np.int32)
    qb = Qs.ctypes.data
    lib.hamming_topk(ibase, qb, N, WORDS, n_over, ids.ctypes.data, ds.ctypes.data)   # warm
    lat = []
    for qi in range(len(Qs)):
        t = time.perf_counter()
        lib.hamming_topk(ibase, ctypes.c_void_p(qb + qi * 96), N, WORDS, n_over,
                         ids.ctypes.data, ds.ctypes.data)
        lat.append(time.perf_counter() - t)
    lat = np.array(lat) * 1e3
    print(f"{n_over:>9} {lat.mean():>13.2f} {1000/lat.mean():>8.0f}")
