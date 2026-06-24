"""FamilyStore — the per-family index triplet + search, over the shared engine.

Each family owns `<family>_index.bin` + `<family>_metadata.jsonl` +
`<family>_index_ids.jsonl` (row-aligned; the wrong-video bug guard from
trace_core.sricp) and registers every record in the shared timeline. Signature width
is per-family (visual/gif=64B, text/persona=96B, raw=ceil(D/8)) — the SDK never relies
on trace_core's global SIG_BYTES env toggle.

Persistence + integrity reuse trace_core.sricp verbatim: append_entry/append_batch
(fsync'd, row-aligned), load_metadata, and diagnose/realign (with SIG_BYTES set to the
family width for the call).
"""
from __future__ import annotations

import threading
import uuid
from pathlib import Path
from typing import List, Optional

import numpy as np

from trace_core import sricp as _sricp

from ..models import SearchResult, FamilyStats

PREVIEW_CHARS = 200


class FamilyStore:
    # Class-level family profile (overridden per concrete family)
    name: str = ""
    sig_bytes: int = 96
    sig_bits: int = 768
    encoder_name: str = "raw"
    requires_timestamp: bool = False
    force_undated: bool = False

    def __init__(self, index_dir, engine, timeline) -> None:
        self.index_dir = Path(index_dir)
        self.engine = engine
        self.timeline = timeline
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.index_dir / f"{self.name}_index.bin"
        self.meta_path = self.index_dir / f"{self.name}_metadata.jsonl"
        self.ids_path = self.index_dir / f"{self.name}_index_ids.jsonl"
        self._lock = threading.RLock()

    # ── subclass hooks ──────────────────────────────────────────────────────────
    def _encode_ingest(self, content):
        raise NotImplementedError

    def _encode_query(self, query):
        raise NotImplementedError

    def _quantize(self, vec) -> np.ndarray:
        raise NotImplementedError

    def _encode_ingest_batch(self, contents) -> Optional[np.ndarray]:
        """Optional batched encoder for ingest_batch; None => per-item path."""
        return None

    def _preview_of(self, content) -> Optional[str]:
        return None

    def _thumbnail_of(self, content, memory_id: str, save: bool = True) -> Optional[str]:
        return None

    # ── helpers ─────────────────────────────────────────────────────────────────
    def _resolve_ts(self, timestamp) -> float:
        if self.force_undated:
            return 0.0
        if self.requires_timestamp and timestamp is None:
            raise ValueError(f"family '{self.name}' requires a timestamp")
        return float(timestamp) if timestamp is not None else 0.0

    def _load_index(self) -> np.ndarray:
        if not self.index_path.exists():
            return np.zeros((0, self.sig_bytes), dtype=np.uint8)
        raw = self.index_path.read_bytes()
        n = len(raw) // self.sig_bytes
        if n == 0:
            return np.zeros((0, self.sig_bytes), dtype=np.uint8)
        return np.frombuffer(raw, dtype=np.uint8).reshape(n, self.sig_bytes).copy()

    def _record(self, memory_id, ts, label, preview, thumb, metadata) -> dict:
        return {
            "memory_id": memory_id,
            "family": self.name,
            "label": label or "",
            "timestamp": ts if ts else None,
            "preview": preview,
            "thumbnail_path": thumb,
            "source": self.name,
            "encoder_version": self.encoder_name,
            "quantizer_version": "sricp_sign_v1",
            "metadata": metadata or {},
        }

    # ── ingest ──────────────────────────────────────────────────────────────────
    def ingest(self, content, *, timestamp=None, label="", metadata=None,
               save_thumbnail: bool = True) -> str:
        ts = self._resolve_ts(timestamp)
        with self._lock:
            vec = self._encode_ingest(content)
            sig = self._quantize(vec)
            memory_id = uuid.uuid4().hex
            preview = self._preview_of(content)
            thumb = self._thumbnail_of(content, memory_id, save=save_thumbnail)
            record = self._record(memory_id, ts, label, preview, thumb, metadata)
            _sricp.append_entry(sig, record, self.index_path, self.meta_path, self.ids_path)
            self.timeline.register(record_id=memory_id, ts=ts, store=self.name,
                                   label=label or None, preview=preview, thumb=thumb)
            return memory_id

    def ingest_batch(self, items: List[dict]) -> List[str]:
        """items: [{content key resolved by caller as 'content', timestamp?, label?, metadata?}]."""
        if not items:
            return []
        contents = [it["content"] for it in items]
        with self._lock:
            batch = self._encode_ingest_batch(contents)
            sigs, records, tl_items, ids = [], [], [], []
            for n, it in enumerate(items):
                ts = self._resolve_ts(it.get("timestamp"))
                vec = batch[n] if batch is not None else self._encode_ingest(it["content"])
                sig = self._quantize(vec)
                memory_id = uuid.uuid4().hex
                preview = self._preview_of(it["content"])
                thumb = self._thumbnail_of(it["content"], memory_id, save=True)
                rec = self._record(memory_id, ts, it.get("label", ""), preview, thumb,
                                   it.get("metadata"))
                sigs.append(sig)
                records.append(rec)
                ids.append(memory_id)
                tl_items.append({"record_id": memory_id, "ts": ts, "store": self.name,
                                 "label": it.get("label") or None, "preview": preview,
                                 "thumb": thumb})
            _sricp.append_batch(np.asarray(sigs, dtype=np.uint8), records,
                                self.index_path, self.meta_path, self.ids_path)
            self.timeline.register_batch(tl_items)
            return ids

    # ── search ──────────────────────────────────────────────────────────────────
    def search(self, query, *, k=10, min_confidence=0.0,
               timestamp_range: Optional[tuple] = None) -> List[SearchResult]:
        with self._lock:
            index = self._load_index()
            meta = _sricp.load_metadata(self.meta_path) if self.meta_path.exists() else []
        if len(index) == 0 or not meta:
            return []
        qsig = self._quantize(self._encode_query(query))
        filtering = min_confidence > 0.0 or timestamp_range is not None
        fetch = min(len(index), max(k * 5, 50)) if filtering else min(k, len(index))
        order, dists = self.engine.search(index, qsig, fetch)

        results: List[SearchResult] = []
        for i, h in zip(order.tolist(), dists.tolist()):
            if i >= len(meta):
                continue
            m = meta[i]
            conf = _sricp.distance_to_confidence(h, sig_bits=self.sig_bits)
            if conf < min_confidence:
                continue
            ts = m.get("timestamp")
            if timestamp_range is not None and ts is not None:
                lo, hi = timestamp_range
                if not (lo <= ts <= hi):
                    continue
            results.append(SearchResult(
                rank=len(results) + 1,
                memory_id=m.get("memory_id", ""),
                hamming_distance=int(h),
                confidence=conf,
                family=self.name,
                label=m.get("label", ""),
                timestamp=ts,
                preview=m.get("preview"),
                thumbnail_path=m.get("thumbnail_path"),
                metadata=m.get("metadata", {}),
            ))
            if len(results) >= k:
                break
        return results

    # ── maintenance ─────────────────────────────────────────────────────────────
    def record_count(self) -> int:
        if not self.index_path.exists():
            return 0
        return self.index_path.stat().st_size // self.sig_bytes

    def stats(self) -> FamilyStats:
        index_bytes = self.index_path.stat().st_size if self.index_path.exists() else 0
        tr = None
        if self.meta_path.exists():
            ts_vals = [m.get("timestamp") for m in _sricp.load_metadata(self.meta_path)]
            ts_vals = [t for t in ts_vals if t]
            if ts_vals:
                tr = (min(ts_vals), max(ts_vals))
        return FamilyStats(
            family=self.name,
            record_count=index_bytes // self.sig_bytes,
            index_bytes=index_bytes,
            encoder=self.encoder_name,
            sig_bytes=self.sig_bytes,
            timestamp_range=tr,
        )

    def _with_width(self, fn):
        old = _sricp.SIG_BYTES
        _sricp.SIG_BYTES = self.sig_bytes
        try:
            return fn()
        finally:
            _sricp.SIG_BYTES = old

    def diagnose(self) -> dict:
        with self._lock:
            return self._with_width(
                lambda: _sricp.diagnose(self.index_path, self.meta_path, self.ids_path)
            )

    def realign(self, backup: bool = True) -> dict:
        with self._lock:
            return self._with_width(
                lambda: _sricp.realign(self.index_path, self.meta_path, self.ids_path,
                                       backup=backup)
            )

    def clear(self) -> int:
        with self._lock:
            n = self.record_count()
            for p in (self.index_path, self.meta_path, self.ids_path):
                if p.exists():
                    p.write_bytes(b"")
            self.timeline.clear(types=[self.name])
            return n

    def export_jsonl(self, path) -> int:
        with self._lock:
            records = _sricp.load_metadata(self.meta_path) if self.meta_path.exists() else []
        import json
        with open(path, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")
        return len(records)


class TextFamilyStore(FamilyStore):
    """Shared logic for mpnet text families (text_dated, text_semantic, persona)."""

    sig_bytes = 96
    sig_bits = 768
    encoder_name = "text_mpnet_v1"

    def _encode_ingest(self, content):
        from .. import encoder_text
        return encoder_text.encode_text(content)

    def _encode_query(self, query):
        from .. import encoder_text
        return encoder_text.encode_text(query)

    def _encode_ingest_batch(self, contents):
        from .. import encoder_text
        return encoder_text.encode_batch(list(contents))

    def _quantize(self, vec):
        from .. import quantizer
        return quantizer.quantize_text(vec)

    def _preview_of(self, content):
        return content[:PREVIEW_CHARS] if isinstance(content, str) else None
