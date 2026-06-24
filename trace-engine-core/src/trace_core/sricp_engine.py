"""SRICP search engine — flat binary index with Hamming distance search."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import List, Tuple

import numpy as np

from .models import MemoryRecord, SearchResult
from .quantizer import hamming_distance_batch, hex_to_signature

logger = logging.getLogger(__name__)


class SRICPEngine:
    def __init__(self):
        self._index: np.ndarray | None = None  # uint8[N, 96]
        self._metadata: List[MemoryRecord] = []
        self._count: int = 0

    def load_index(self, index_path: str | Path, metadata: List[MemoryRecord]) -> None:
        index_path = Path(index_path)
        if not index_path.exists():
            raise FileNotFoundError(f"Binary index not found: {index_path}")
        raw = np.fromfile(index_path, dtype=np.uint8)
        if raw.nbytes % 96 != 0:
            raise ValueError(f"Binary index size {raw.nbytes} not divisible by 96")
        self._count = raw.nbytes // 96
        self._index = raw.reshape(self._count, 96)
        self._metadata = metadata
        if len(metadata) != self._count:
            raise ValueError(
                f"Metadata count {len(metadata)} != index count {self._count}"
            )
        logger.info("SRICP index loaded: %d records, %d bytes", self._count, raw.nbytes)

    @property
    def count(self) -> int:
        return self._count

    @property
    def index_size_bytes(self) -> int:
        return self._count * 96

    def search(self, signature_hex: str, k: int = 10) -> Tuple[List[SearchResult], float]:
        """Search for top-k nearest memories by Hamming distance.

        Returns (results, latency_ms).
        """
        if self._index is None:
            raise RuntimeError("Index not loaded. Call load_index() first.")

        query = hex_to_signature(signature_hex)
        t0 = time.perf_counter()
        distances = hamming_distance_batch(self._index, query)
        top_k_idx = np.argpartition(distances, min(k, self._count - 1))[:k]
        top_k_idx = top_k_idx[np.argsort(distances[top_k_idx])]
        latency_ms = (time.perf_counter() - t0) * 1000.0

        results = []
        for rank, idx in enumerate(top_k_idx):
            meta = self._metadata[int(idx)]
            results.append(SearchResult(
                rank=rank + 1,
                memory_id=meta.memory_id,
                hamming_distance=int(distances[idx]),
                family=meta.family,
                recommended_action=meta.recommended_action,
                outcome_label=meta.outcome_label,
            ))
        return results, latency_ms
