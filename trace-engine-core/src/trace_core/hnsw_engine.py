"""HNSW approximate nearest-neighbor baseline using hnswlib.

Falls back gracefully if hnswlib is not installed.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from .models import MemoryRecord, SearchResult

logger = logging.getLogger(__name__)

try:
    import hnswlib  # type: ignore
    HNSWLIB_AVAILABLE = True
except ImportError:
    HNSWLIB_AVAILABLE = False
    logger.warning("hnswlib not available — HNSW baseline will be disabled.")


class HNSWEngine:
    def __init__(self):
        self._index: Optional[object] = None
        self._metadata: List[MemoryRecord] = []
        self.available = HNSWLIB_AVAILABLE

    def build(
        self,
        vectors: np.ndarray,
        metadata: List[MemoryRecord],
        M: int = 16,
        ef_construction: int = 200,
        ef_search: int = 64,
    ) -> None:
        if not HNSWLIB_AVAILABLE:
            logger.warning("hnswlib not available, skipping HNSW build.")
            return
        if vectors.dtype != np.float32:
            vectors = vectors.astype(np.float32)
        n, dim = vectors.shape
        # Normalize for cosine similarity
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms = np.where(norms < 1e-8, 1.0, norms)
        vectors = (vectors / norms).astype(np.float32)

        self._index = hnswlib.Index(space="cosine", dim=dim)
        self._index.init_index(max_elements=n, ef_construction=ef_construction, M=M)
        self._index.add_items(vectors)
        self._index.set_ef(ef_search)
        self._metadata = metadata
        logger.info("HNSW index built: %d records, M=%d, ef=%d", n, M, ef_search)

    def save(self, path: str | Path) -> None:
        if self._index is not None:
            self._index.save_index(str(path))

    def load(self, path: str | Path, metadata: List[MemoryRecord], dim: int = 768) -> None:
        if not HNSWLIB_AVAILABLE:
            return
        self._index = hnswlib.Index(space="cosine", dim=dim)
        self._index.load_index(str(path))
        self._metadata = metadata
        logger.info("HNSW index loaded from %s", path)

    def search(self, query_vec: np.ndarray, k: int = 10) -> Tuple[List[SearchResult], float]:
        """ANN search. Returns (results, latency_ms)."""
        if self._index is None or not HNSWLIB_AVAILABLE:
            return [], 0.0
        query_vec = query_vec.astype(np.float32)
        norm = float(np.linalg.norm(query_vec))
        if norm > 1e-8:
            query_vec = query_vec / norm

        t0 = time.perf_counter()
        labels, distances = self._index.knn_query(query_vec, k=k)
        latency_ms = (time.perf_counter() - t0) * 1000.0

        results = []
        for rank, (idx, dist) in enumerate(zip(labels[0], distances[0])):
            meta = self._metadata[int(idx)]
            results.append(SearchResult(
                rank=rank + 1,
                memory_id=meta.memory_id,
                cosine_similarity=float(1.0 - dist),
                family=meta.family,
                recommended_action=meta.recommended_action,
                outcome_label=meta.outcome_label,
            ))
        return results, latency_ms
