"""Exact float32 cosine similarity search — ground-truth baseline."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np

from .models import MemoryRecord, SearchResult

logger = logging.getLogger(__name__)


class FloatEngine:
    def __init__(self):
        self._vectors: np.ndarray | None = None  # float32[N, 768], L2-normalized
        self._metadata: List[MemoryRecord] = []

    def load(self, vectors_path: str | Path, metadata: List[MemoryRecord]) -> None:
        vectors_path = Path(vectors_path)
        if not vectors_path.exists():
            raise FileNotFoundError(f"Float vectors not found: {vectors_path}")
        self._vectors = np.load(str(vectors_path))
        if self._vectors.dtype != np.float32:
            self._vectors = self._vectors.astype(np.float32)
        if self._vectors.ndim != 2 or self._vectors.shape[1] != 768:
            raise ValueError(f"Expected shape [N, 768], got {self._vectors.shape}")
        self._metadata = metadata
        # Normalize rows for cosine similarity via dot product
        norms = np.linalg.norm(self._vectors, axis=1, keepdims=True)
        norms = np.where(norms < 1e-8, 1.0, norms)
        self._vectors = (self._vectors / norms).astype(np.float32)
        logger.info("Float index loaded: %d records", len(self._metadata))

    @property
    def size_bytes(self) -> int:
        if self._vectors is None:
            return 0
        return self._vectors.nbytes

    def search(self, query_vec: np.ndarray, k: int = 10) -> Tuple[List[SearchResult], float]:
        """Exact cosine search. Returns (results, latency_ms)."""
        if self._vectors is None:
            raise RuntimeError("Float index not loaded.")
        query_vec = query_vec.astype(np.float32)
        norm = float(np.linalg.norm(query_vec))
        if norm > 1e-8:
            query_vec = query_vec / norm

        t0 = time.perf_counter()
        scores = self._vectors @ query_vec
        top_k_idx = np.argpartition(scores, -min(k, len(scores)))[-k:]
        top_k_idx = top_k_idx[np.argsort(-scores[top_k_idx])]
        latency_ms = (time.perf_counter() - t0) * 1000.0

        results = []
        for rank, idx in enumerate(top_k_idx):
            meta = self._metadata[int(idx)]
            results.append(SearchResult(
                rank=rank + 1,
                memory_id=meta.memory_id,
                cosine_similarity=float(scores[idx]),
                family=meta.family,
                recommended_action=meta.recommended_action,
                outcome_label=meta.outcome_label,
            ))
        return results, latency_ms
