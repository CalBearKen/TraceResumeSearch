"""Functional core smoke tests using the `raw` family (no model downloads required)."""
import numpy as np

import trace as tr


def test_quantizer_parity():
    from trace import quantizer as q
    import trace_core.quantizer as tcq
    v = np.random.default_rng(1).standard_normal(768).astype(np.float32)
    assert np.array_equal(q.quantize_text(v), tcq.quantize(v))


def test_raw_roundtrip(tmp_path):
    with tr.TraceIndex(tmp_path, families=["raw"], require_license=False) as idx:
        rng = np.random.default_rng(0)
        base = rng.standard_normal(128).astype(np.float32)
        idx.ingest_vector(base, family="raw", label="base")
        for i in range(19):
            idx.ingest_vector(rng.standard_normal(128).astype(np.float32),
                              family="raw", label=f"v{i}")

        res = idx.search_vector(base, family="raw", k=5)
        assert res, "expected results"
        assert res[0].label == "base"
        assert res[0].hamming_distance == 0
        assert res[0].confidence == 1.0
        assert res[0].rank == 1

        st = idx.status()
        assert st.families["raw"].record_count == 20
        assert st.total_records == 20
        assert st.families["raw"].sig_bytes == 16  # ceil(128/8)


def test_recall_at_time(tmp_path):
    with tr.TraceIndex(tmp_path, families=["raw"], require_license=False) as idx:
        t0 = 1_000_000.0
        v = np.ones(64, np.float32)
        idx.ingest_vector(v, family="raw", timestamp=t0, label="a")
        idx.ingest_vector(v, family="raw", timestamp=t0 + 100, label="b")
        idx.ingest_vector(v, family="raw", timestamp=t0 + 99_999, label="c")

        rows = idx.recall_at_time(t0, window_seconds=3600)
        labels = [r.label for r in rows]
        assert "a" in labels and "b" in labels
        assert "c" not in labels          # outside the ±window
        assert rows[0].label == "a"        # closest to pivot first
        assert rows[0].family == "raw"
        assert rows[0].distance_from_pivot_s == 0.0


def test_unknown_family_raises(tmp_path):
    import pytest
    with tr.TraceIndex(tmp_path, families=["raw"], require_license=False) as idx:
        with pytest.raises(ValueError):
            idx.ingest("hi", family="text_dated")  # not enabled on this index
