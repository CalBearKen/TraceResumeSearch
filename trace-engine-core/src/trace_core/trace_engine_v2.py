import numpy as np
import time
import os

DIM_BITS  = 768
DIM_BYTES = 96   # 768 / 8


def _hamming_batch(index: np.ndarray, query: np.ndarray) -> np.ndarray:
    """
    Vectorized Hamming distance between index (N, 96) uint8 and query (96,) uint8.
    Returns (N,) int32 distance array.

    Uses the same XOR + unpackbits + sum approach as the live SRICP engine
    to guarantee identical distance values.
    """
    xor = np.bitwise_xor(index, query[None, :])
    return np.unpackbits(xor, axis=1, bitorder='little').sum(axis=1).astype(np.int32)


class AdaptiveBitBalancer:
    """
    Maintains per-dimension running mean for adaptive sign-based quantization.
    Threshold adapts to distributional shift without storing historical vectors.
    """

    def __init__(self, dim: int = DIM_BITS):
        self._mean  = np.zeros(dim, dtype=np.float64)
        self._count = 0

    def update(self, v: np.ndarray) -> None:
        self._count += 1
        self._mean += (v - self._mean) / self._count

    def quantize(self, v: np.ndarray, update: bool = True) -> np.ndarray:
        """
        Binarize v relative to per-dimension running mean, then pack into bytes.
        Returns (96,) uint8 packed vector.
        """
        if update:
            self.update(v)
        bits = (v > self._mean).astype(np.uint8)
        return np.packbits(bits, bitorder='little')





class TRACEEngineV2:
    """
    TRACE v2: Bit-balanced, memory-mapped binary search engine using exhaustive linear scan.
    Designed for edge devices with ≤2 GB available RAM, trading CPU cycles for perfect exact-match accuracy.
    """

    def __init__(self, index_path: str, n_vectors: int):
        self.index_path = index_path
        self.n_vectors  = n_vectors
        self.index:    np.ndarray | None = None
        self.balancer  = AdaptiveBitBalancer()

    def load_index(self, mmap_mode: bool = True) -> None:
        """
        Load binary index. mmap_mode=True enables zero-copy loading via page faults,
        permitting index files larger than available physical RAM.
        """
        t0 = time.time()
        if mmap_mode:
            self.index = np.memmap(
                self.index_path, dtype=np.uint8, mode='r',
                shape=(self.n_vectors, DIM_BYTES)
            )
        else:
            with open(self.index_path, 'rb') as f:
                raw = f.read()
            self.index = np.frombuffer(raw, dtype=np.uint8).reshape(
                self.n_vectors, DIM_BYTES)

        load_mode = 'mmap (zero-copy)' if mmap_mode else 'RAM'
        print(f"Index loaded in {time.time()-t0:.2f}s | "
              f"{self.n_vectors * DIM_BYTES / (1024**2):.1f} MB nominal | "
              f"mode={load_mode}")

    def quantize(self, embedding: np.ndarray, update_balancer: bool = True) -> np.ndarray:
        """Convert float embedding to packed binary via adaptive bit-balancing."""
        return self.balancer.quantize(embedding, update=update_balancer)

    def search(self, query_bits: np.ndarray, k: int = 10) -> tuple:
        """
        Search for k nearest neighbors of packed binary query using exhaustive scan.
        Returns (ids, hamming_distances).
        """
        dists  = _hamming_batch(self.index, query_bits)
        top_k  = np.argpartition(dists, k)[:k]
        order  = np.argsort(dists[top_k])
        return top_k[order], dists[top_k[order]]

    def add_vector(self, embedding: np.ndarray) -> int:
        """
        Append-only index update: quantize and append to index file.
        Returns the new vector's ID.
        """
        packed = self.balancer.quantize(embedding, update=True)
        with open(self.index_path, 'ab') as f:
            f.write(packed.tobytes())
        new_id = self.n_vectors
        self.n_vectors += 1
        return new_id


if __name__ == "__main__":
    # Smoke test with a synthetic 10k-vector index
    N_TEST   = 10_000
    INDEX_F  = 'test_index_v2.bin'

    # Generate and write synthetic index
    synthetic = np.random.randint(0, 256, (N_TEST, DIM_BYTES), dtype=np.uint8)
    synthetic.tofile(INDEX_F)

    engine = TRACEEngineV2(INDEX_F, N_TEST)
    engine.load_index(mmap_mode=False)

    # Fake float query — quantize with adaptive balancer
    float_query = np.random.randn(DIM_BITS).astype(np.float32)
    packed_query = engine.quantize(float_query)

    print("\nBrute-force scan warm-up...")
    t0 = time.time()
    ids_bf, dists_bf = engine.search(packed_query, k=10)
    print(f"Brute-Force Search: {(time.time()-t0)*1000:.2f}ms")
    print("Top-10 IDs:    ", ids_bf)
    print("Top-10 Dists:  ", dists_bf)

    os.remove(INDEX_F)
