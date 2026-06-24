"""Pure tool implementations behind the MCP server.

These functions take a TraceIndex and return plain dicts in the exact shapes from
TRACE_MCP_Server_Spec.md. They have no `mcp` dependency, so they are unit-testable
without the MCP runtime; server.py binds them to FastMCP. Return shapes (keys like
`confidence`, `preview`, `distance_from_pivot_s`) are a contract agents rely on —
do not rename.
"""
from __future__ import annotations

import base64
import io
import time
from typing import List, Optional

ALL_FAMILIES = ["visual", "text_dated", "text_semantic", "gif_mood", "persona"]


def _result_dict(r) -> dict:
    return {
        "rank": r.rank,
        "memory_id": r.memory_id,
        "confidence": round(r.confidence, 4),
        "hamming_distance": r.hamming_distance,
        "label": r.label,
        "preview": r.preview,
        "timestamp": r.timestamp,
        "family": r.family,
    }


# ── ingest ────────────────────────────────────────────────────────────────────

def ingest(idx, text: str, *, family: str = "text_dated",
           timestamp: Optional[float] = None, label: str = "",
           metadata: Optional[dict] = None) -> dict:
    memory_id = idx.ingest(text, family=family, timestamp=timestamp,
                           label=label, metadata=metadata)
    return {"memory_id": memory_id, "family": family,
            "sig_bytes": idx.families[family].sig_bytes}


def ingest_image(idx, *, image_path: Optional[str] = None,
                 image_b64: Optional[str] = None,
                 timestamp: Optional[float] = None, label: str = "") -> dict:
    if image_path:
        image = image_path
    elif image_b64:
        from PIL import Image
        image = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert("RGB")
    else:
        raise ValueError("provide image_path or image_b64")
    memory_id = idx.ingest_image(image, family="visual", timestamp=timestamp, label=label)
    meta = idx.families["visual"]
    thumb = None
    # surface the thumbnail path from the just-written metadata tail
    try:
        from trace_core import sricp as _s
        recs = _s.load_metadata(meta.meta_path)
        if recs:
            thumb = recs[-1].get("thumbnail_path")
    except Exception:
        pass
    return {"memory_id": memory_id, "family": "visual", "thumbnail_path": thumb}


def _chunk(text: str, chunk_size: int, overlap: int) -> List[str]:
    words = text.split()
    if not words:
        return []
    step = max(1, chunk_size - overlap)
    return [" ".join(words[i:i + chunk_size]) for i in range(0, len(words), step)]


def ingest_document(idx, file_path: str, *, family: str = "text_semantic",
                    chunk_size: int = 400, chunk_overlap: int = 50,
                    timestamp: Optional[float] = None, label: str = "") -> dict:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    chunks = _chunk(text, chunk_size, chunk_overlap)
    items = [{"text": c, "timestamp": timestamp, "label": label or file_path}
             for c in chunks]
    ids = idx.ingest_batch(items, family=family) if items else []
    return {"chunks_ingested": len(ids), "memory_ids": ids, "family": family}


# ── search ────────────────────────────────────────────────────────────────────

def search(idx, query: str, *, family: str = "text_dated", k: int = 10,
           min_confidence: float = 0.05,
           timestamp_start: Optional[float] = None,
           timestamp_end: Optional[float] = None) -> dict:
    ts_range = None
    if timestamp_start is not None and timestamp_end is not None:
        ts_range = (timestamp_start, timestamp_end)
    t0 = time.perf_counter()
    results = idx.search(query, family=family, k=k, min_confidence=min_confidence,
                         timestamp_range=ts_range)
    latency_ms = (time.perf_counter() - t0) * 1000.0
    return {"results": [_result_dict(r) for r in results],
            "latency_ms": round(latency_ms, 3),
            "index_size": idx.families[family].record_count()}


def search_image(idx, *, query_text: Optional[str] = None,
                 image_path: Optional[str] = None, k: int = 5) -> dict:
    t0 = time.perf_counter()
    if image_path:
        results = idx.search_image(image_path, family="visual", k=k)
    elif query_text is not None:
        results = idx.search(query_text, family="visual", k=k)  # cross-modal text->images
    else:
        raise ValueError("provide query_text or image_path")
    latency_ms = (time.perf_counter() - t0) * 1000.0
    return {"results": [_result_dict(r) for r in results],
            "latency_ms": round(latency_ms, 3),
            "index_size": idx.families["visual"].record_count()}


def recall_at_time(idx, timestamp: float, *, window_seconds: float = 7200.0,
                   families: Optional[List[str]] = None, k: int = 20) -> dict:
    rows = idx.recall_at_time(timestamp, window_seconds=window_seconds,
                              families=families, k=k)
    return {
        "results": [{
            "record_id": r.record_id,
            "ts": r.ts,
            "family": r.family,
            "label": r.label,
            "preview": r.preview,
            "distance_from_pivot_s": r.distance_from_pivot_s,
            "thumbnail_path": r.thumbnail_path,
            "video_file": r.video_file,
            "video_time_s": r.video_time_s,
        } for r in rows],
        "families_searched": families if families is not None else sorted(idx.families),
        "pivot": timestamp,
        "window_seconds": window_seconds,
    }


def status(idx) -> dict:
    st = idx.status()
    next_checkin = None
    if st.last_checkin is not None:
        from trace import config as _cfg
        next_checkin = st.last_checkin + _cfg.CHECKIN_INTERVAL_S
    return {
        "index_dir": st.index_dir,
        "total_records": st.total_records,
        "total_bytes": st.total_bytes,
        "families": {name: {"count": s.record_count, "bytes": s.index_bytes,
                            "encoder": s.encoder, "sig_bytes": s.sig_bytes}
                     for name, s in st.families.items()},
        "license_status": st.license_status,
        "last_checkin": st.last_checkin,
        "next_checkin_by": next_checkin,
    }
