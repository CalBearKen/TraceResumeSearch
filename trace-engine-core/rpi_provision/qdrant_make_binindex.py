"""Make the 96-byte binary index + query signatures (sign-packed) for the Pi coarse tier."""
import numpy as np
import qdrant_corpus as qc
X, Q = qc.gen()
sp = lambda M: np.ascontiguousarray(np.packbits((M > 0).astype(np.uint8), axis=1, bitorder="little"))
np.save("/work/rpi_provision/binindex.npy", sp(X))
np.save("/work/rpi_provision/qsigs.npy", sp(Q))
print("binindex", sp(X).shape, sp(X).nbytes // 1024, "KB   qsigs", sp(Q).shape)
