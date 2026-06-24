#!/usr/bin/env python3
"""Recall@10 benchmark: naive sign-bit vs PCA-ITQ vs PCA-ITQ + float rerank.

Usage
-----
    # First fit the rotation (if not already done):
    python scripts/bench_recall.py --fit

    # Then run the full benchmark:
    python scripts/bench_recall.py

    # Run with custom corpus size and rerank oversampling:
    python scripts/bench_recall.py --n-corpus 20000 --oversample 50

    # Fit then benchmark in one shot:
    python scripts/bench_recall.py --fit --n-corpus 15000

See README.md for full details.
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "src"))

import numpy as np

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bench_recall")

# ── constants ─────────────────────────────────────────────────────────────────
# Use the same DATA_DIR as trace_core.config so the quantizer picks up the
# rotation files automatically.  Fall back to /work/data if config is absent.
try:
    from trace_core.config import DATA_DIR as _CONFIG_DATA_DIR
    DATA_DIR = Path(_CONFIG_DATA_DIR)
except Exception:
    DATA_DIR = _REPO / "data"
log.debug("DATA_DIR = %s", DATA_DIR)
N_QUERIES = 200         # number of query vectors
K = 10                  # recall@K
DEFAULT_N_CORPUS = 10_000
DEFAULT_OVERSAMPLE = 32  # rerank oversample factor: retrieve this many binary candidates


# ── corpus generation ─────────────────────────────────────────────────────────

def _load_or_generate_corpus(n: int, target_cos: float = 0.80) -> np.ndarray:
    """Return float32[n+N_QUERIES, 768] corpus.

    Uses the spherical-cap model so every point has cosine similarity
    exactly `target_cos` to its cluster centre — this gives realistic
    retrieval hardness (same-cluster cos ≈ target_cos^2 ≈ 0.64, across
    clusters ≈ 0).  A random Gaussian corpus (noise 0.3/dim) would be
    essentially uniform on the sphere with cos ≈ 0 everywhere, making
    recall ≈ 1/N regardless of the retrieval algorithm.
    """
    cache = DATA_DIR / f"bench_corpus_{n}_cos{int(target_cos*100)}.npy"
    if cache.exists():
        log.info("Loading cached corpus from %s", cache)
        X = np.load(str(cache))
        if X.shape == (n + N_QUERIES, 768):
            return X
        log.warning("Cached corpus shape mismatch — regenerating.")

    total = n + N_QUERIES
    D = 768
    log.info("Generating synthetic spherical-cap corpus (%d × %d, target_cos=%.2f) …",
             total, D, target_cos)
    rng = np.random.default_rng(0)
    n_clusters = max(50, total // 50)   # ~50 points per cluster
    # Random unit-sphere cluster centres
    centres = rng.standard_normal((n_clusters, D)).astype(np.float32)
    centres /= np.linalg.norm(centres, axis=1, keepdims=True)

    alpha = float(target_cos)           # cosine sim to cluster centre
    beta = float(np.sqrt(1.0 - alpha ** 2))  # perpendicular component

    assignments = rng.integers(0, n_clusters, size=total)
    X = np.empty((total, D), dtype=np.float32)
    for i in range(total):
        c = centres[assignments[i]]
        perp = rng.standard_normal(D).astype(np.float32)
        perp -= (perp @ c) * c           # remove component along c
        pn = float(np.linalg.norm(perp))
        if pn > 1e-8:
            perp /= pn
        X[i] = alpha * c + beta * perp   # unit vector, cos(v,c)=alpha exactly

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    np.save(str(cache), X)
    log.info("Saved corpus to %s", cache)
    return X


def _try_load_real_embeddings(n: int) -> np.ndarray | None:
    """Try to generate embeddings from the real sentence-transformer model.

    Returns float32[n+N_QUERIES, 768] or None if the model is unavailable.
    """
    cache = DATA_DIR / f"real_corpus_{n}.npy"
    if cache.exists():
        X = np.load(str(cache))
        if X.shape[0] >= n + N_QUERIES and X.shape[1] == 768:
            log.info("Loaded real embeddings from cache (%s)", cache)
            return X[: n + N_QUERIES]

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        return None

    log.info("Loading sentence-transformers model …")
    try:
        model = SentenceTransformer("sentence-transformers/all-mpnet-base-v2")
    except Exception as e:
        log.warning("Could not load model: %s — using synthetic corpus", e)
        return None

    # Generate diverse sentences
    templates = [
        "The robot detects {} near the {}.",
        "A {} is observed approaching the {}.",
        "The sensor registers {} in the {} zone.",
        "Emergency: {} detected at {} position.",
        "Normal operation: {} is present at {}.",
        "The {} moved toward the {} obstacle.",
        "Hazard warning: {} close to {}.",
        "System alert: {} entering {} area.",
    ]
    nouns_a = [
        "human", "vehicle", "robot arm", "conveyor belt", "forklift",
        "crate", "barrel", "sensor", "warning light", "worker",
        "falling object", "static obstacle", "moving platform", "door",
        "pallet", "shelf", "guard rail", "emergency exit", "pipe", "cable",
    ]
    nouns_b = [
        "left", "right", "front", "rear", "upper", "lower", "central",
        "perimeter", "workspace", "loading", "storage", "transit",
        "designated", "restricted", "safety", "inspection", "target",
        "approach", "departure", "staging",
    ]
    total_needed = n + N_QUERIES
    texts = []
    idx = 0
    while len(texts) < total_needed:
        t = templates[idx % len(templates)]
        a = nouns_a[(idx // len(templates)) % len(nouns_a)]
        b = nouns_b[(idx // (len(templates) * len(nouns_a))) % len(nouns_b)]
        texts.append(t.format(a, b))
        idx += 1

    log.info("Encoding %d texts …", len(texts))
    X = model.encode(texts, batch_size=64, convert_to_numpy=True,
                     normalize_embeddings=False, show_progress_bar=True)
    X = X.astype(np.float32)
    # L2-normalise
    norms = np.linalg.norm(X, axis=1, keepdims=True)
    X = (X / np.where(norms < 1e-8, 1.0, norms)).astype(np.float32)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    np.save(str(cache), X)
    log.info("Saved real embeddings to %s", cache)
    return X


# ── quantisation helpers ───────────────────────────────────────────────────────

def _build_binary_index(corpus: np.ndarray, use_rotation: bool,
                        mean: np.ndarray | None, R: np.ndarray | None) -> np.ndarray:
    """Build a uint8[N,96] binary index from corpus float vectors."""
    from trace_core.quantizer import EMBEDDING_DIM, SIGNATURE_BYTES
    N = len(corpus)
    index = np.empty((N, SIGNATURE_BYTES), dtype=np.uint8)
    for i, vec in enumerate(corpus):
        if use_rotation and mean is not None and R is not None:
            v = (vec - mean) @ R
        else:
            v = vec
        bits = (v > 0).astype(np.uint8)
        index[i] = np.packbits(bits, bitorder="little")
    return index


def _hamming_search(index: np.ndarray, query_sig: np.ndarray, k: int) -> np.ndarray:
    """Return top-k indices by ascending Hamming distance."""
    xor = np.bitwise_xor(index, query_sig[None, :])
    dists = np.unpackbits(xor, axis=1, bitorder="little").sum(axis=1).astype(np.int32)
    if k >= len(dists):
        return np.argsort(dists)[:k]
    part = np.argpartition(dists, k)[:k]
    return part[np.argsort(dists[part])]


def _cosine_top_k(corpus_norm: np.ndarray, query_norm: np.ndarray, k: int) -> np.ndarray:
    """Exact cosine top-k (ground truth)."""
    scores = corpus_norm @ query_norm
    if k >= len(scores):
        return np.argsort(-scores)[:k]
    part = np.argpartition(scores, -k)[-k:]
    return part[np.argsort(-scores[part])]


def _compute_recall(
    corpus_norm: np.ndarray,
    query_vecs: np.ndarray,
    binary_index: np.ndarray,
    mean: np.ndarray | None,
    R: np.ndarray | None,
    use_rotation: bool,
    oversample: int = 1,
    k: int = K,
) -> float:
    """Compute recall@k averaged over all queries.

    If oversample > 1: retrieve oversample*k binary candidates, rerank by float
    cosine, then take top-k from that shortlist.
    """
    n_queries = len(query_vecs)
    hits = 0
    retrieve_k = k * oversample

    for q in query_vecs:
        # Ground-truth top-k by float cosine
        gt_set = set(_cosine_top_k(corpus_norm, q, k).tolist())

        # Build binary query
        if use_rotation and mean is not None and R is not None:
            q_rot = (q - mean) @ R
        else:
            q_rot = q
        q_bits = (q_rot > 0).astype(np.uint8)
        q_sig = np.packbits(q_bits, bitorder="little")

        # Binary search (optionally with oversampling)
        candidates = _hamming_search(binary_index, q_sig, retrieve_k)

        if oversample > 1:
            # Float rerank of the candidate shortlist
            cand_vecs = corpus_norm[candidates]
            rerank_scores = cand_vecs @ q
            top_k_local = np.argsort(-rerank_scores)[:k]
            final_ids = set(candidates[top_k_local].tolist())
        else:
            final_ids = set(candidates[:k].tolist())

        hits += len(gt_set & final_ids)

    return hits / (n_queries * k)


# ── fit helper ────────────────────────────────────────────────────────────────

def fit_rotation(corpus: np.ndarray, n_itq_iters: int = 50) -> tuple[np.ndarray, np.ndarray]:
    from trace_core.pca_itq import fit_pca_itq
    log.info("Fitting PCA-ITQ on %d vectors …", len(corpus))
    mean, R = fit_pca_itq(corpus, n_itq_iters=n_itq_iters, data_dir=DATA_DIR)
    log.info("PCA-ITQ fit complete.")
    return mean, R


# ── main benchmark ─────────────────────────────────────────────────────────────

def run_benchmark(
    n_corpus: int = DEFAULT_N_CORPUS,
    n_itq_iters: int = 50,
    do_fit: bool = False,
    oversample_values: list[int] | None = None,
    use_real_embeddings: bool = True,
) -> dict:
    if oversample_values is None:
        oversample_values = [1, 4, 8, 16, 32, 64]

    # ── 1. Load / generate corpus ──────────────────────────────────────────
    corpus_all: np.ndarray | None = None
    if use_real_embeddings:
        corpus_all = _try_load_real_embeddings(n_corpus)
    if corpus_all is None:
        log.info("Using synthetic corpus.")
        corpus_all = _load_or_generate_corpus(n_corpus)

    corpus = corpus_all[:n_corpus]
    query_vecs = corpus_all[n_corpus: n_corpus + N_QUERIES]

    # L2-normalise corpus for float cosine ground truth
    norms = np.linalg.norm(corpus, axis=1, keepdims=True)
    corpus_norm = (corpus / np.where(norms < 1e-8, 1.0, norms)).astype(np.float32)
    q_norms = np.linalg.norm(query_vecs, axis=1, keepdims=True)
    queries_norm = (query_vecs / np.where(q_norms < 1e-8, 1.0, q_norms)).astype(np.float32)

    # ── 2. Optionally fit ITQ ──────────────────────────────────────────────
    if do_fit:
        mean, R = fit_rotation(corpus, n_itq_iters=n_itq_iters)
    else:
        # Try loading existing rotation
        from trace_core.pca_itq import load_rotation
        rot = load_rotation(DATA_DIR)
        if rot is None:
            log.warning("No rotation found. Run with --fit to train. Benchmarking naive only.")
            mean, R = None, None
        else:
            mean, R = rot

    # ── 3. Build binary indexes ────────────────────────────────────────────
    log.info("Building naive binary index …")
    t0 = time.perf_counter()
    naive_index = _build_binary_index(corpus, use_rotation=False, mean=None, R=None)
    log.info("Naive index built in %.1f s", time.perf_counter() - t0)

    itq_index = None
    if mean is not None and R is not None:
        log.info("Building PCA-ITQ binary index …")
        t0 = time.perf_counter()
        itq_index = _build_binary_index(corpus, use_rotation=True, mean=mean, R=R)
        log.info("ITQ index built in %.1f s", time.perf_counter() - t0)

    # ── 4. Compute recall ──────────────────────────────────────────────────
    results: dict[str, float] = {}

    log.info("Benchmarking naive sign-bit (no rotation) …")
    r_naive = _compute_recall(corpus_norm, queries_norm, naive_index,
                              None, None, use_rotation=False, oversample=1)
    results["naive_sign_bit"] = r_naive
    log.info("  recall@%d (naive sign-bit): %.4f", K, r_naive)

    if itq_index is not None:
        log.info("Benchmarking PCA-ITQ (no rerank) …")
        r_itq = _compute_recall(corpus_norm, queries_norm, itq_index,
                                mean, R, use_rotation=True, oversample=1)
        results["pca_itq"] = r_itq
        log.info("  recall@%d (PCA-ITQ, no rerank): %.4f", K, r_itq)

        for ov in oversample_values:
            tag = f"pca_itq_rerank_{ov}x"
            log.info("Benchmarking PCA-ITQ + rerank %dx …", ov)
            r = _compute_recall(corpus_norm, queries_norm, itq_index,
                                mean, R, use_rotation=True, oversample=ov)
            results[tag] = r
            log.info("  recall@%d (PCA-ITQ + rerank %dx): %.4f", K, ov, r)

    return results


def _print_table(results: dict, n_corpus: int) -> None:
    """Pretty-print the recall table."""
    sep = "─" * 52
    print()
    print(sep)
    print(f"  TRACE PCA-ITQ  Recall@{K} Benchmark")
    print(f"  Corpus: {n_corpus:,} vectors | Queries: {N_QUERIES}")
    print(sep)
    print(f"  {'Method':<36s}  {'Recall@10':>9s}")
    print(sep)
    for k, v in results.items():
        bar = "█" * int(v * 20)
        print(f"  {k:<36s}  {v:>7.4f}  {bar}")
    print(sep)
    print()

    # Storage note
    corpus_float_mb = n_corpus * 768 * 4 / 1e6
    corpus_binary_mb = n_corpus * 96 / 1e6
    rerank_candidates = 32  # default oversample
    rerank_store_mb = n_corpus * 768 * 4 / 1e6  # full float store needed for rerank
    print("  Storage cost note:")
    print(f"    Binary index    : {corpus_binary_mb:.2f} MB  ({n_corpus:,} × 96 B)")
    print(f"    Float store     : {corpus_float_mb:.2f} MB  ({n_corpus:,} × 3072 B)")
    print(f"    32× compression ratio applies ONLY to binary index.")
    print(f"    Float rerank requires the FULL float store to be in RAM.")
    print(f"    For rerank@{rerank_candidates}x: shortlist {rerank_candidates*K} → float cosine → top-{K}.")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="TRACE PCA-ITQ recall benchmark")
    parser.add_argument("--fit", action="store_true",
                        help="Fit (or re-fit) the PCA-ITQ rotation before benchmarking")
    parser.add_argument("--n-corpus", type=int, default=DEFAULT_N_CORPUS,
                        help=f"Corpus size (default {DEFAULT_N_CORPUS})")
    parser.add_argument("--itq-iters", type=int, default=50,
                        help="Number of ITQ iterations (default 50)")
    parser.add_argument("--oversample", type=str, default="1,4,8,16,32,64",
                        help="Comma-separated oversample values (default 1,4,8,16,32,64)")
    parser.add_argument("--no-real", action="store_true",
                        help="Skip real sentence-transformer model; use synthetic corpus")
    args = parser.parse_args()

    ov_vals = [int(x) for x in args.oversample.split(",")]

    results = run_benchmark(
        n_corpus=args.n_corpus,
        n_itq_iters=args.itq_iters,
        do_fit=args.fit,
        oversample_values=ov_vals,
        use_real_embeddings=not args.no_real,
    )

    _print_table(results, args.n_corpus)

    # Save results for BUILD_LOG
    out_path = DATA_DIR / "bench_recall_results.txt"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        f.write(f"corpus_size={args.n_corpus}\n")
        f.write(f"n_queries={N_QUERIES}\n")
        f.write(f"k={K}\n")
        for method, recall in results.items():
            f.write(f"{method}={recall:.6f}\n")
    log.info("Results saved to %s", out_path)


if __name__ == "__main__":
    main()
