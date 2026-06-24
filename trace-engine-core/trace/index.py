"""TraceIndex — the public facade over the family stores + timeline + engine.

Surface frozen by TRACE_SDK_API_Spec.md §2. A TraceIndex is a dict[str, FamilyStore]
plus one shared TimelineRegistry and one HammingEngine handle.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

import numpy as np

from . import config as _cfg
from ._engine import HammingEngine
from .auth import LicenseManager
from .families import make_family
from .models import IndexStatus, SearchResult, TimelineResult
from .timeline import TimelineRegistry

_DEFAULT_FAMILIES = ("text_dated", "text_semantic")


class TraceIndex:
    def __init__(
        self,
        index_dir,
        *,
        families: Optional[List[str]] = None,
        require_license: bool = True,
        offline_grace_hours: int = 72,
        encoder_device: str = "cpu",
        engine_backend: str = "software",
    ) -> None:
        self.index_dir = Path(os.path.expanduser(str(index_dir)))
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.encoder_device = encoder_device
        self._closed = False

        self._license = LicenseManager(license_dir=str(_cfg.TRACE_LICENSE_DIR))
        if require_license:
            self._license.ensure_valid(offline_grace_hours=offline_grace_hours)

        self.engine = HammingEngine(backend=engine_backend or _cfg.TRACE_ENGINE_BACKEND)
        self.timeline = TimelineRegistry(self.index_dir / "timeline.db")

        names = list(families) if families is not None else list(_DEFAULT_FAMILIES)
        self.families = {
            name: make_family(name, self.index_dir, self.engine, self.timeline)
            for name in names
        }

    # ── internal ────────────────────────────────────────────────────────────────
    def _family(self, name: str):
        try:
            return self.families[name]
        except KeyError:
            raise ValueError(
                f"family '{name}' is not enabled on this index "
                f"(enabled: {sorted(self.families)}). Pass it to TraceIndex(families=[...])."
            )

    # ── ingest ──────────────────────────────────────────────────────────────────
    def ingest(self, text: str, *, family: str = "text_dated",
               timestamp: Optional[float] = None, label: str = "",
               metadata: Optional[dict] = None) -> str:
        return self._family(family).ingest(
            text, timestamp=timestamp, label=label, metadata=metadata)

    def ingest_image(self, image, *, family: str = "visual",
                     timestamp: Optional[float] = None, label: str = "",
                     metadata: Optional[dict] = None, save_thumbnail: bool = True) -> str:
        return self._family(family).ingest(
            image, timestamp=timestamp, label=label, metadata=metadata,
            save_thumbnail=save_thumbnail)

    def ingest_vector(self, vector: np.ndarray, *, family: str = "raw",
                      timestamp: Optional[float] = None, label: str = "",
                      metadata: Optional[dict] = None) -> str:
        return self._family(family).ingest(
            vector, timestamp=timestamp, label=label, metadata=metadata)

    def ingest_batch(self, items: List[dict], *, family: str = "text_dated",
                     batch_size: int = 64) -> List[str]:
        norm = []
        for it in items:
            content = it.get("text", it.get("image", it.get("vector")))
            norm.append({
                "content": content,
                "timestamp": it.get("timestamp"),
                "label": it.get("label", ""),
                "metadata": it.get("metadata"),
            })
        return self._family(family).ingest_batch(norm)

    # ── search ──────────────────────────────────────────────────────────────────
    def search(self, query: str, *, family: str = "text_dated", k: int = 10,
               min_confidence: float = 0.0,
               timestamp_range: Optional[tuple] = None) -> List[SearchResult]:
        return self._family(family).search(
            query, k=k, min_confidence=min_confidence, timestamp_range=timestamp_range)

    def search_image(self, image, *, family: str = "visual", k: int = 10,
                     min_confidence: float = 0.0) -> List[SearchResult]:
        return self._family(family).search(image, k=k, min_confidence=min_confidence)

    def search_vector(self, vector: np.ndarray, *, family: str = "raw",
                      k: int = 10) -> List[SearchResult]:
        return self._family(family).search(vector, k=k)

    def recall_at_time(self, timestamp: float, *, window_seconds: float = 7200.0,
                       families: Optional[List[str]] = None,
                       k: int = 20) -> List[TimelineResult]:
        return self.timeline.recall_at_time(
            timestamp, window_seconds=window_seconds, families=families, k=k)

    # ── maintenance ─────────────────────────────────────────────────────────────
    def status(self) -> IndexStatus:
        fam_stats = {name: fam.stats() for name, fam in self.families.items()}
        return IndexStatus(
            index_dir=str(self.index_dir),
            families=fam_stats,
            timeline_records=self.timeline.count(),
            total_records=sum(s.record_count for s in fam_stats.values()),
            total_bytes=sum(s.index_bytes for s in fam_stats.values()),
            license_status=self._license.status(),
            last_checkin=self._license.last_checkin(),
        )

    def diagnose(self) -> dict:
        return {name: fam.diagnose() for name, fam in self.families.items()}

    def realign(self, *, backup: bool = True) -> dict:
        return {name: fam.realign(backup=backup) for name, fam in self.families.items()}

    def clear_family(self, family: str) -> int:
        return self._family(family).clear()

    def export_jsonl(self, path, family: str) -> int:
        return self._family(family).export_jsonl(path)

    def close(self) -> None:
        if not self._closed:
            self.engine.close()
            self._closed = True

    def __enter__(self) -> "TraceIndex":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
