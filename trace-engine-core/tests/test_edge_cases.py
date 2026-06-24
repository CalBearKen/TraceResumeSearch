"""Edge-case coverage: filters, raw width, clear, export, realign repair."""
import numpy as np
import pytest

import trace as tr


def _mk(tmp_path):
    return tr.TraceIndex(tmp_path, families=["raw"], require_license=False)


def test_min_confidence_filter(tmp_path):
    with _mk(tmp_path) as idx:
        rng = np.random.default_rng(3)
        base = rng.standard_normal(64).astype(np.float32)
        idx.ingest_vector(base, family="raw", label="exact")
        for _ in range(30):
            idx.ingest_vector(rng.standard_normal(64).astype(np.float32), family="raw")
        res = idx._family("raw").search(base, k=10, min_confidence=0.99)
        assert len(res) == 1 and res[0].label == "exact" and res[0].confidence == 1.0


def test_timestamp_range_filter(tmp_path):
    with _mk(tmp_path) as idx:
        v = np.ones(64, np.float32)
        idx.ingest_vector(v, family="raw", timestamp=100.0, label="a")
        idx.ingest_vector(v, family="raw", timestamp=200.0, label="b")
        idx.ingest_vector(v, family="raw", timestamp=300.0, label="c")
        res = idx._family("raw").search(v, k=10, timestamp_range=(150.0, 250.0))
        assert {r.label for r in res} == {"b"}


def test_raw_dim_mismatch(tmp_path):
    with _mk(tmp_path) as idx:
        idx.ingest_vector(np.ones(64, np.float32), family="raw")
        with pytest.raises(ValueError):
            idx.ingest_vector(np.ones(32, np.float32), family="raw")


def test_clear_family(tmp_path):
    with _mk(tmp_path) as idx:
        for i in range(5):
            idx.ingest_vector(np.ones(64, np.float32), family="raw", timestamp=float(i + 1))
        assert idx.status().families["raw"].record_count == 5
        assert idx.clear_family("raw") == 5
        assert idx.status().families["raw"].record_count == 0
        assert idx.timeline.count() == 0


def test_export_jsonl(tmp_path):
    out = tmp_path / "export.jsonl"
    with _mk(tmp_path) as idx:
        for i in range(7):
            idx.ingest_vector(np.ones(64, np.float32), family="raw", label=f"v{i}")
        assert idx.export_jsonl(out, "raw") == 7
        assert sum(1 for _ in open(out)) == 7


def test_realign_repairs_corruption(tmp_path):
    with _mk(tmp_path) as idx:
        for i in range(4):
            idx.ingest_vector(np.ones(64, np.float32), family="raw", label=f"v{i}")
        fam = idx._family("raw")
        with open(fam.meta_path, "a", encoding="utf-8") as f:
            f.write('{"memory_id":"ghost","label":"ghost"}\n')  # stray, no index row
        assert not idx.diagnose()["raw"]["aligned"]
        rep = idx.realign()["raw"]
        assert rep["rows_after"] == 4
        assert idx.diagnose()["raw"]["aligned"]
