"""PCA-ITQ learned rotation for TRACE binary embeddings.

Implements the Iterative Quantization (ITQ) algorithm from:
  Gong & Lazebnik, "Iterative Quantization: A Procrustean Approach to Learning
  Binary Codes," CVPR 2011.

Pipeline:
  1. Center vectors by subtracting the mean.
  2. Project onto the top-d PCA directions (full 768-d here).
  3. ITQ: find an orthogonal rotation R that minimises ||sign(Xc@R) - Xc@R||_F.

Files persisted to DATA_DIR:
  pca_itq_mean.npy   float32[768]
  pca_itq_R.npy      float32[768,768]
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

MEAN_FILE = "pca_itq_mean.npy"
R_FILE = "pca_itq_R.npy"

_cached_mean: np.ndarray | None = None
_cached_R: np.ndarray | None = None


def fit_pca_itq(
    X: np.ndarray,
    n_itq_iters: int = 50,
    data_dir: str | Path | None = None,
    rng_seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Fit PCA + ITQ rotation on a float32[N,768] corpus.

    Args:
        X:            Training embeddings, shape (N, 768), float32.
        n_itq_iters:  Number of ITQ refinement iterations (default 50).
        data_dir:     Where to save mean.npy and R.npy. If None the files are
                      NOT saved (caller is responsible for persistence).
        rng_seed:     Seed for the initial random orthogonal matrix.

    Returns:
        (mean, R) where mean is float32[768] and R is float32[768,768].
    """
    X = np.asarray(X, dtype=np.float32)
    N, D = X.shape
    if D != 768:
        raise ValueError(f"Expected 768-D embeddings, got {D}")
    logger.info("PCA-ITQ fit: N=%d, D=%d, iters=%d", N, D, n_itq_iters)

    # Step 1 – centre
    mean = X.mean(axis=0).astype(np.float32)
    Xc = (X - mean).astype(np.float32)

    # Step 2 – PCA: full 768-d orthonormal basis.
    # When N >= D: economy SVD of Xc gives Vt [D,D] directly.
    # When N < D (e.g. small test corpora): economy SVD gives Vt [N,D];
    #   use the covariance eigen-decomposition to get a full [D,D] basis.
    logger.info("Computing PCA …")
    if N >= D:
        _, _, Vt = np.linalg.svd(Xc, full_matrices=False)  # Vt: [D, D]
    else:
        # Covariance [D,D] approach — works for any N
        C = (Xc.T @ Xc) / max(N - 1, 1)
        _, eigvecs = np.linalg.eigh(C)      # cols sorted ascending
        Vt = eigvecs[:, ::-1].T             # rows sorted descending variance
        Vt = Vt.astype(np.float32)
    Xpca = (Xc @ Vt.T).astype(np.float32)  # project: [N, D]

    # Step 3 – ITQ
    rng = np.random.default_rng(rng_seed)
    # Random orthogonal initialisation via QR
    rand_mat = rng.standard_normal((D, D)).astype(np.float32)
    R, _ = np.linalg.qr(rand_mat)  # R: [D, D] orthogonal

    logger.info("Running %d ITQ iterations …", n_itq_iters)
    for it in range(n_itq_iters):
        # Binary codes from current projection
        B = np.sign(Xpca @ R)          # [N, D],  ±1  (0 stays 0, benign)
        B[B == 0] = 1

        # Procrustes step: minimise ||B - Xpca @ R||_F
        # B.T @ Xpca = U S Vt  =>  R_new = (U @ Vt).T
        U, _s, Vt2 = np.linalg.svd(B.T @ Xpca, full_matrices=False)
        R = (U @ Vt2).T.astype(np.float32)

        if (it + 1) % 10 == 0:
            residual = float(np.mean((B - Xpca @ R) ** 2))
            logger.info("  iter %3d/%d  residual=%.6f", it + 1, n_itq_iters, residual)

    # Compose: final rotation in original space = Vt.T @ R
    R_full = (Vt.T @ R).astype(np.float32)  # [D, D]

    if data_dir is not None:
        data_dir = Path(data_dir)
        data_dir.mkdir(parents=True, exist_ok=True)
        np.save(str(data_dir / MEAN_FILE), mean)
        np.save(str(data_dir / R_FILE), R_full)
        logger.info("Saved %s and %s to %s", MEAN_FILE, R_FILE, data_dir)

    return mean, R_full


def load_rotation(data_dir: str | Path) -> tuple[np.ndarray, np.ndarray] | None:
    """Load (mean, R) from data_dir. Returns None if files are absent."""
    global _cached_mean, _cached_R
    data_dir = Path(data_dir)
    mean_path = data_dir / MEAN_FILE
    r_path = data_dir / R_FILE
    if not mean_path.exists() or not r_path.exists():
        return None
    if _cached_mean is None or _cached_R is None:
        _cached_mean = np.load(str(mean_path)).astype(np.float32)
        _cached_R = np.load(str(r_path)).astype(np.float32)
        logger.info("Loaded PCA-ITQ rotation from %s", data_dir)
    return _cached_mean, _cached_R


def clear_rotation_cache() -> None:
    """Invalidate in-memory rotation cache (call after re-fitting)."""
    global _cached_mean, _cached_R
    _cached_mean = None
    _cached_R = None


def apply_rotation(vec: np.ndarray, mean: np.ndarray, R: np.ndarray) -> np.ndarray:
    """Apply the learned rotation: returns (vec - mean) @ R as float32[768]."""
    return ((vec.astype(np.float32) - mean) @ R).astype(np.float32)
