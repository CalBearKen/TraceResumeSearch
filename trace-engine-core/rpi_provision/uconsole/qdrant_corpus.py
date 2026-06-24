"""Deterministic clustered corpus shared by every stage (host, container, Pi).
Same seed -> bit-identical vectors everywhere (numpy PCG64), so no big files move."""
import numpy as np

SEED = 20260616
N = 50_000
DIM = 768
N_CLUSTERS = 100
N_QUERIES = 500
K = 10


def gen():
    rng = np.random.default_rng(SEED)
    centers = rng.standard_normal((N_CLUSTERS, DIM)).astype(np.float32)
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    assign = rng.integers(0, N_CLUSTERS, N)
    X = centers[assign] + 0.18 * rng.standard_normal((N, DIM)).astype(np.float32)
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    qi = rng.integers(0, N, N_QUERIES)
    Q = X[qi] + 0.10 * rng.standard_normal((N_QUERIES, DIM)).astype(np.float32)
    Q /= np.linalg.norm(Q, axis=1, keepdims=True)
    return X.astype(np.float32), Q.astype(np.float32)


def ground_truth(X, Q, k=K):
    """Exact cosine top-k (X, Q are L2-normalized -> cosine = dot)."""
    gt = []
    for i in range(0, len(Q), 100):
        sims = Q[i:i + 100] @ X.T
        gt.append(np.argpartition(-sims, k, axis=1)[:, :k])
    return [set(int(j) for j in row) for row in np.vstack(gt)]
