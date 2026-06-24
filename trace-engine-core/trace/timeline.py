"""Cross-modal timeline — adapts trace_core.memory_registry.MemoryRegistry.

One SQLite `timeline.db` spans all families (joined on the Unix-epoch `ts`), enabling
recall_at_time(): the flagship cross-modal temporal pivot. Implemented on top of
MemoryRegistry.around() (bilateral ±window, closest-first, skips undated ts=0 rows).
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from trace_core.memory_registry import MemoryRegistry

from .models import TimelineResult


class TimelineRegistry:
    def __init__(self, db_path: str | Path) -> None:
        self._reg = MemoryRegistry(Path(db_path))

    def register(
        self,
        *,
        record_id: str,
        ts: float,
        store: str,
        label: Optional[str] = None,
        preview: Optional[str] = None,
        thumb: Optional[str] = None,
        video_file: Optional[str] = None,
        video_time_s: Optional[float] = None,
    ) -> str:
        return self._reg.register(
            record_id=record_id, ts=ts, store=store, label=label,
            preview=preview, thumb=thumb, video_file=video_file, video_time_s=video_time_s,
        )

    def register_batch(self, items: list[dict]) -> None:
        self._reg.register_batch(items)

    def recall_at_time(
        self,
        timestamp: float,
        *,
        window_seconds: float = 7200.0,
        families: Optional[List[str]] = None,
        k: int = 20,
    ) -> List[TimelineResult]:
        """All records within ±window_seconds of `timestamp`, closest-first, top-k.

        Undated records (ts=0) are excluded by MemoryRegistry.around. `families=None`
        spans every family.
        """
        rows = self._reg.around(
            timestamp, radius_s=window_seconds, types=families, limit=max(k, 10000)
        )
        out: List[TimelineResult] = []
        for r in rows[:k]:
            ts = float(r.get("ts", 0.0))
            out.append(TimelineResult(
                record_id=r.get("record_id", ""),
                ts=ts,
                family=r.get("store", ""),
                label=r.get("label"),
                preview=r.get("preview"),
                thumbnail_path=r.get("thumb"),
                video_file=r.get("video_file"),
                video_time_s=r.get("video_time_s"),
                distance_from_pivot_s=abs(ts - timestamp),
            ))
        return out

    def count(self) -> int:
        return self._reg.count()

    def count_by_type(self) -> dict:
        return self._reg.count_by_type()

    def clear(self, types: Optional[List[str]] = None) -> int:
        return self._reg.clear(types=types)
