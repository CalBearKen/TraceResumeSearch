"""Unit tests for the MCP tool logic (no `mcp` runtime needed)."""
import pytest

import trace as tr
from trace import encoder_text
from trace.mcp import tools as T

pytestmark = pytest.mark.skipif(
    not encoder_text.available(), reason="text extra not installed"
)


def _idx(tmp_path):
    return tr.TraceIndex(tmp_path, families=list(T.ALL_FAMILIES), require_license=False)


def test_ingest_search_status_tools(tmp_path):
    now = 1_700_000_000.0
    with _idx(tmp_path) as idx:
        r1 = T.ingest(idx, "The harbor was foggy and grey.", family="text_dated",
                      timestamp=now, label="harbor")
        assert r1["memory_id"] and r1["family"] == "text_dated" and r1["sig_bytes"] == 96
        T.ingest(idx, "Tacos downtown at noon.", family="text_dated",
                 timestamp=now + 30, label="tacos")
        T.ingest(idx, "Dana prefers tea.", family="persona", label="pref")

        sr = T.search(idx, "misty docks", family="text_dated", k=5, min_confidence=0.0)
        assert sr["results"], sr
        assert sr["results"][0]["label"] == "harbor"
        assert set(sr["results"][0]) == {
            "rank", "memory_id", "confidence", "hamming_distance",
            "label", "preview", "timestamp", "family"}
        assert "latency_ms" in sr and "index_size" in sr

        rc = T.recall_at_time(idx, now, window_seconds=120, k=10)
        labels = {x["label"] for x in rc["results"]}
        assert "harbor" in labels and "tacos" in labels
        assert rc["pivot"] == now and rc["window_seconds"] == 120
        assert rc["results"][0]["distance_from_pivot_s"] == 0.0

        st = T.status(idx)
        assert st["total_records"] == 3
        assert st["families"]["text_dated"]["sig_bytes"] == 96
        assert st["license_status"] == "valid"


def test_ingest_document_chunks(tmp_path):
    doc = tmp_path / "doc.txt"
    doc.write_text(" ".join(f"word{i}" for i in range(1000)), encoding="utf-8")
    with _idx(tmp_path) as idx:
        res = T.ingest_document(idx, str(doc), family="text_semantic",
                                chunk_size=400, chunk_overlap=50)
        assert res["chunks_ingested"] >= 2
        assert len(res["memory_ids"]) == res["chunks_ingested"]
        assert res["family"] == "text_semantic"
