"""Text-family end-to-end tests (skipped if the `text` extra isn't installed)."""
import numpy as np
import pytest

import trace as tr
from trace import encoder_text

pytestmark = pytest.mark.skipif(
    not encoder_text.available(), reason="text extra (sentence-transformers) not installed"
)


def test_text_search_and_recall(tmp_path):
    now = 1_700_000_000.0
    with tr.TraceIndex(tmp_path, families=["text_dated", "text_semantic", "persona"],
                       require_license=False) as idx:
        idx.ingest("The harbor was foggy and the boats sat quietly in the mist.",
                   family="text_dated", timestamp=now, label="harbor")
        idx.ingest("We ate spicy tacos downtown around noon.",
                   family="text_dated", timestamp=now + 10, label="tacos")
        idx.ingest("Python is a popular programming language.",
                   family="text_semantic", label="py")
        idx.ingest("Dana prefers tea over coffee.",
                   family="persona", metadata={"role": "preference"})

        res = idx.search("misty docks by the water", family="text_dated", k=2)
        assert res
        assert res[0].label == "harbor"          # semantically closest
        assert 0.0 <= res[0].confidence <= 1.0
        assert res[0].preview.startswith("The harbor")

        rows = idx.recall_at_time(now, window_seconds=60)
        labels = {r.label for r in rows}
        assert "harbor" in labels and "tacos" in labels   # both dated, in window

        st = idx.status()
        assert st.families["text_dated"].sig_bytes == 96
        assert st.families["text_dated"].encoder == "text_mpnet_v1"
        assert st.total_records == 4


def test_text_batch_ingest(tmp_path):
    now = 1_700_000_000.0
    with tr.TraceIndex(tmp_path, families=["text_dated"], require_license=False) as idx:
        items = [{"text": f"event number {i}", "timestamp": now + i, "label": f"e{i}"}
                 for i in range(8)]
        ids = idx.ingest_batch(items, family="text_dated")
        assert len(ids) == 8 and len(set(ids)) == 8
        assert idx.status().families["text_dated"].record_count == 8
        d = idx.diagnose()["text_dated"]
        assert d["aligned"], d
